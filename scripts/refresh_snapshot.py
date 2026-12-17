#!/usr/bin/env python3
"""Refresh docs/data.json — a labelled, real snapshot of Solana pools.

Stdlib only.  Three transports, in this order:

  1. RENTDUE_CG_HELPER   path to a local CoinGecko helper CLI (called as
                         ``helper get /api/v3/onchain/... --param k=v``,
                         JSON on stdout).  This is how the shipped
                         snapshot was made: the key stays inside the
                         helper and never touches this repository.
  2. keyless             the public GeckoTerminal API (default when no
                         helper is configured; slower pacing, and the
                         Analyst megafilter screens are skipped because
                         they do not exist keyless).
  3. COINGECKO_API_KEY   your own key, only when you ask for it with
                         ``--transport env``.  Sent as a header, never
                         printed, never written to disk.

Politeness is not optional: a delay between calls, a hard call cap, and
HTTP 429 stops the whole run immediately (no retry loop, no working
around a rate limit).  On failure the helper must print a JSON envelope
{"status": <code>, "error": ...} on stdout or stderr; the parser reads
the status field, never greps the text for a code.  The snapshot records when it was generated, from
what, with which parameters, and exactly how many calls it cost.

Curation, stated plainly: four pools that motivated the project are
always included; then several SOL/USDC pools across DEXes (same pair,
very different rent); then a spread of large / mid / long-tail reserves
with DEX diversity preferred.  Pools whose token symbols are spam
(URLs, junk characters) or clearly offensive are filtered out of the
demo set.  Nothing is invented: a mandatory pool that has died stays
in the file with its real (tiny) numbers and a note, and the engine's
window rules decide what can honestly be shown.

Bars: [ts, rel_open, rel_close, vol_usd].  Relative price is the base
token priced in the quote token (``currency=token``), because
impermanent loss is about the pair, not about dollars; USD volume comes
from the matching ``currency=usd`` call (the volume field of a
token-currency response is denominated in the quote token, not USD).
15-minute bars are trimmed to ~8 days, 1-hour bars to ~35 days.

pair_key alphabetises the two symbols ("SOL/USDC" for both directions)
so same-pair pools group together, while base/quote keep the pool's
real direction and the relative price follows that direction.
"""

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOL_MINT = "So11111111111111111111111111111111111111112"
MANDATORY = [
    "Czfq3xZZDmsdGdUyrNLtRhGc47cXcZtLG4crryfu44zE",   # Orca SOL/USDC
    "4VYczzu1oryPPrRHKeT5aWykNNQZo7rCNZ9SHLqtCqD6",   # PumpSwap SCHRO/SOL
    "8sKQHfjNhvmAw94PhfvfMcytmqW6jmxvwieYyzXCCPu",   # HumidiFi SOL/USDC
    "FJs4LN9SpSUW5gdePMbBitncsLfh7ZvE7r4XaVUQ7LXt",   # Meteora ANT/USDC
]
# Demo curation only: keep spam/offensive tickers out of the snapshot.
BLOCKED = ("http", "www.", ".com", ".fun", ".io", ".xyz", "t.me", "porn",
           "sex", "dick", "cock", "pussy", "fuck", "shit", "nigg", "rape",
           "hitler", "nazi", "pedo", "cum", "boob", "onlyfans", "airdrop",
           "claim", "free$", "scam")
SYMBOL_OK = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-]{0,14}$")

# Keyless pacing: 13s between calls (~4.6/min) — the attic sibling's cadence, above the
# swagger's ~10 calls/minute floor (6s) with headroom, and under nope's 16s.
KEYLESS_DELAY_SECONDS = 13.0


class RateLimited(RuntimeError):
    pass


class ApiError(RuntimeError):
    pass


def _helper_envelope(stdout, stderr):
    """The helper's explicit failure envelope {"status": <http code>, "error": ...},
    on stdout or stderr; None when it printed no envelope (caller falls back to text)."""
    for text in (stdout, stderr):
        try:
            payload = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(payload, dict) and isinstance(payload.get("status"), int):
            return payload
    return None


# Legacy helper (text only): a genuine 429 is an HTTP status line --
# "HTTP/1.1 429 ..." or "HTTP 429 Too Many Requests". We do not grep for
# "429" anywhere: a pool id or path containing 429 must not stop the run.
LEGACY_HTTP_429_RE = re.compile(
    r"(?m)^\s*HTTP/(?:\d(?:\.\d)?\s+)?429\b"
    r"|^\s*HTTP\s+429\s+(?:Too Many Requests|rate[- ]limit)\b")


class Client:
    def __init__(self, transport, delay, cap):
        self.transport, self.delay, self.cap = transport, delay, cap
        self.calls = 0
        self.helper = os.environ.get("RENTDUE_CG_HELPER")
        if transport == "helper" and not self.helper:
            raise SystemExit("RENTDUE_CG_HELPER is not set")
        if transport == "env" and not os.environ.get("COINGECKO_API_KEY"):
            raise SystemExit("COINGECKO_API_KEY is not set")

    @property
    def source(self):
        return {
            "helper": "CoinGecko onchain API (Analyst) via local helper CLI",
            "env": "CoinGecko onchain API via COINGECKO_API_KEY from the environment",
            "keyless": "GeckoTerminal public API (keyless)",
        }[self.transport]

    def get(self, path, **params):
        """One GET of an onchain path like networks/solana/pools/<addr>."""
        if self.calls >= self.cap:
            raise ApiError(f"call cap {self.cap} reached; refusing more calls")
        if self.calls:
            time.sleep(self.delay)
        self.calls += 1
        if self.transport == "helper":
            cmd = [sys.executable, self.helper, "get", f"/api/v3/onchain/{path}"]
            for k, v in params.items():
                cmd += ["--param", f"{k}={v}"]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
            if r.returncode:
                envelope = _helper_envelope(r.stdout, r.stderr)
                legacy_429 = bool(LEGACY_HTTP_429_RE.search(r.stdout or "")
                                  or LEGACY_HTTP_429_RE.search(r.stderr or ""))
                if (envelope is not None and envelope.get("status") == 429) or legacy_429:
                    raise RateLimited(f"HTTP 429 on {path}; stopping, no retry")
                detail = (envelope or {}).get("error") or (r.stdout or r.stderr)[:300]
                raise ApiError(f"{path}: helper exit {r.returncode}: {detail}")
            return json.loads(r.stdout)
        if self.transport == "env":
            url = f"https://pro-api.coingecko.com/api/v3/onchain/{path}"
            headers = {"x-cg-pro-api-key": os.environ["COINGECKO_API_KEY"],
                       "accept": "application/json"}
        else:
            url = f"https://api.geckoterminal.com/api/v2/{path}"
            headers = {"accept": "application/json"}
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise RateLimited(f"HTTP 429 on {path}; stopping, no retry") from e
            raise ApiError(f"{path}: HTTP {e.code}") from e


def fnum(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def included_map(payload):
    return {x["id"]: x for x in payload.get("included") or []}


def token_of(pool, rel, inc):
    ref = ((pool.get("relationships") or {}).get(rel) or {}).get("data") or {}
    rec = inc.get(ref.get("id"), {})
    at = rec.get("attributes") or {}
    address = at.get("address") or (ref.get("id") or "").removeprefix("solana_")
    return {"symbol": (at.get("symbol") or "").strip(), "address": address}


def normalise(pool, inc):
    at = pool["attributes"]
    base, quote = token_of(pool, "base_token", inc), token_of(pool, "quote_token", inc)
    if not base["symbol"] or not quote["symbol"]:      # fall back to "A / B"
        parts = [s.strip() for s in (at.get("name") or "").split("/")]
        if len(parts) == 2:
            base["symbol"], quote["symbol"] = base["symbol"] or parts[0], quote["symbol"] or parts[1]
    dex = (((pool.get("relationships") or {}).get("dex") or {}).get("data") or {}).get("id") or "unknown"
    tx = ((at.get("transactions") or {}).get("h24") or {})
    fee = fnum(at.get("pool_fee_percentage"))
    return {
        "address": at["address"], "name": at.get("name") or f"{base['symbol']} / {quote['symbol']}",
        "dex": dex, "base": base, "quote": quote,
        "pair_key": "/".join(sorted([base["symbol"], quote["symbol"]])),
        "reserve_usd": fnum(at.get("reserve_in_usd")) or 0.0,
        "volume_h24_usd": fnum((at.get("volume_usd") or {}).get("h24")) or 0.0,
        "tx_h24": (tx.get("buys", 0) + tx.get("sells", 0)) if tx else None,
        "pool_created_at": at.get("pool_created_at"),
        "fee_percentage": fee,
    }


def clean(p):
    for s in (p["base"]["symbol"], p["quote"]["symbol"]):
        if not SYMBOL_OK.match(s or "") or any(b in s.lower() for b in BLOCKED):
            return False
    return not any(b in p["name"].lower() for b in BLOCKED)


def fetch_list(client, path, notes, optional=False, **params):
    try:
        payload = client.get(path, include="base_token,quote_token,dex", **params)
    except RateLimited:
        raise
    except ApiError as e:
        if not optional:
            raise
        notes.append(f"screen skipped ({e})")
        return []
    inc = included_map(payload)
    return [normalise(p, inc) for p in payload.get("data") or []]


def detail(client, address):
    payload = client.get(f"networks/solana/pools/{address}",
                         include="base_token,quote_token,dex")
    return normalise(payload["data"], included_map(payload))


def pick(cands, chosen, want, dex_cap=9, pair_cap=2):
    """Greedily add pools, preferring DEXes not yet well represented."""
    have = {p["address"] for p in chosen}
    while len(chosen) < want:
        dex_n, pair_n = {}, {}
        for p in chosen:
            dex_n[p["dex"]] = dex_n.get(p["dex"], 0) + 1
            pair_n[p["pair_key"]] = pair_n.get(p["pair_key"], 0) + 1
        pool = [p for p in cands if p["address"] not in have
                and dex_n.get(p["dex"], 0) < dex_cap
                and (p["pair_key"] == "SOL/USDC" or pair_n.get(p["pair_key"], 0) < pair_cap)]
        if not pool:
            return
        pool.sort(key=lambda p: (dex_n.get(p["dex"], 0), -p["volume_h24_usd"]))
        chosen.append(pool[0]); have.add(pool[0]["address"])


def sig(x, digits=8):
    return float(f"{x:.{digits}g}") if x else 0.0


def bars(client, address, timeframe, aggregate, limit, keep_seconds):
    rel = client.get(f"networks/solana/pools/{address}/ohlcv/{timeframe}",
                     aggregate=aggregate, limit=limit, currency="token", token="base")
    usd = client.get(f"networks/solana/pools/{address}/ohlcv/{timeframe}",
                     aggregate=aggregate, limit=limit, currency="usd", token="base")
    rel_rows = {int(r[0]): r for r in rel["data"]["attributes"]["ohlcv_list"]}
    usd_rows = {int(r[0]): r for r in usd["data"]["attributes"]["ohlcv_list"]}
    out = []
    for ts in sorted(set(rel_rows) & set(usd_rows)):
        o, c, v = float(rel_rows[ts][1]), float(rel_rows[ts][4]), float(usd_rows[ts][5])
        if o > 0 and c > 0 and v >= 0:
            out.append([ts, sig(o), sig(c), round(v, 2)])
    if out:
        cutoff = out[-1][0] - keep_seconds
        out = [b for b in out if b[0] >= cutoff]
    return out


def slug(p):
    raw = f"{p['dex']}-{p['base']['symbol']}-{p['quote']['symbol']}-{p['address'][:6]}"
    return re.sub(r"[^a-z0-9]+", "-", raw.lower()).strip("-")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--transport", choices=["auto", "helper", "keyless", "env"],
                    default="auto",
                    help="auto: helper if RENTDUE_CG_HELPER is set, else keyless")
    ap.add_argument("--pools", type=int, default=30)
    ap.add_argument("--cap", type=int, default=220, help="hard API call cap")
    ap.add_argument("--delay", type=float, default=None)
    ap.add_argument("--out", default=str(ROOT / "docs" / "data.json"))
    args = ap.parse_args(argv)
    transport = args.transport
    if transport == "auto":
        transport = "helper" if os.environ.get("RENTDUE_CG_HELPER") else "keyless"
    delay = args.delay if args.delay is not None else (KEYLESS_DELAY_SECONDS if transport == "keyless" else 0.3)
    client = Client(transport, delay, args.cap)
    notes = []
    try:
        chosen = [detail(client, a) for a in MANDATORY]
        for p in chosen:
            if p["reserve_usd"] < 1000:
                notes.append(f"mandatory pool {p['name']} ({p['dex']}) reserve is "
                             f"${p['reserve_usd']:,.0f} at refresh time; kept with "
                             "its real numbers, not replaced silently")
        cands = {}
        screens = [
            ("networks/solana/pools", dict(page=1, sort="h24_volume_usd_desc"), False),
            (f"networks/solana/tokens/{SOL_MINT}/pools",
             dict(page=1, sort="h24_volume_usd_desc"), False),
        ]
        if transport != "keyless":   # Analyst screens; do not exist keyless
            screens += [
                ("pools/megafilter", dict(page=1, networks="solana",
                    reserve_in_usd_min=1000000, reserve_in_usd_max=250000000,
                    h24_volume_usd_min=200000, pool_created_hour_min=48,
                    sort="h24_volume_usd_desc"), True),
                ("pools/megafilter", dict(page=1, networks="solana",
                    reserve_in_usd_min=100000, reserve_in_usd_max=1000000,
                    h24_volume_usd_min=100000, h24_volume_usd_max=4000000,
                    pool_created_hour_min=48, sort="h24_volume_usd_desc"), True),
                ("pools/megafilter", dict(page=2, networks="solana",
                    reserve_in_usd_min=100000, reserve_in_usd_max=1000000,
                    h24_volume_usd_min=100000, h24_volume_usd_max=4000000,
                    pool_created_hour_min=48, sort="h24_volume_usd_desc"), True),
                ("pools/megafilter", dict(page=1, networks="solana",
                    reserve_in_usd_min=10000, reserve_in_usd_max=120000,
                    h24_volume_usd_min=30000, h24_volume_usd_max=2000000,
                    pool_created_hour_min=48, sort="h24_volume_usd_desc"), True),
                ("pools/megafilter", dict(page=2, networks="solana",
                    reserve_in_usd_min=10000, reserve_in_usd_max=120000,
                    h24_volume_usd_min=30000, h24_volume_usd_max=2000000,
                    pool_created_hour_min=48, sort="h24_volume_usd_desc"), True),
            ]
        for path, params, optional in screens:
            for p in fetch_list(client, path, notes, optional=optional, **params):
                cands.setdefault(p["address"], p)
        now = datetime.datetime.now(datetime.timezone.utc)
        def old_enough(p):
            try:
                made = datetime.datetime.strptime(
                    p["pool_created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(
                        tzinfo=datetime.timezone.utc)
            except (TypeError, ValueError):
                return False
            return (now - made).total_seconds() >= 48 * 3600
        # Sanity, stated: no $551B "reserves" (a real row this filter was
        # written for), and non-mandatory pools must be old enough to have
        # a window worth stress-testing.
        usable = [p for p in cands.values()
                  if clean(p) and 10000 <= p["reserve_usd"] <= 250_000_000
                  and p["volume_h24_usd"] > 0 and old_enough(p)]
        target = args.pools + 10          # spares, in case OHLCV comes back empty
        pick([p for p in usable if p["pair_key"] == "SOL/USDC"], chosen, 7, dex_cap=2)
        pick([p for p in usable if p["reserve_usd"] >= 1_000_000], chosen, 14)
        pick([p for p in usable if 100_000 <= p["reserve_usd"] < 1_000_000], chosen, 24)
        pick([p for p in usable if p["reserve_usd"] < 150_000], chosen, target)
        pick(usable, chosen, target)

        pools = []
        for i, p in enumerate(chosen):
            if len(pools) >= args.pools:
                break
            if i >= len(MANDATORY):
                try:
                    p = detail(client, p["address"])   # fresh reserve + fee field
                except RateLimited:
                    raise
                except ApiError as e:
                    notes.append(f"detail failed for {p['name']}, kept list row ({e})")
            try:
                b15 = bars(client, p["address"], "minute", 15, 800, 8 * 86400)
                b1h = bars(client, p["address"], "hour", 1, 900, 35 * 86400)
            except RateLimited:
                raise
            except ApiError as e:
                notes.append(f"OHLCV failed for {p['name']} ({p['dex']}): {e}")
                continue
            def span(rows, bar_s):
                return rows[-1][0] + bar_s - rows[0][0] if rows else 0
            if i >= len(MANDATORY) and span(b15, 900) < 0.8 * 86400 \
                    and span(b1h, 3600) < 0.8 * 7 * 86400:
                notes.append(f"{p['name']} ({p['dex']}) has no usable window "
                             f"(bars15={len(b15)}, bars1h={len(b1h)}); skipped")
                continue
            pools.append({"id": slug(p), **p, "bars15": b15, "bars1h": b1h})
            print(f"[{len(pools)}/{args.pools}] {p['name']:<22} {p['dex']:<14} "
                  f"reserve ${p['reserve_usd']:>13,.0f} bars15={len(b15)} "
                  f"bars1h={len(b1h)} calls={client.calls}", flush=True)
    except RateLimited as e:
        print(f"STOPPED: {e} (after {client.calls} calls; snapshot NOT written)",
              file=sys.stderr)
        return 2

    ids = [p["id"] for p in pools]
    assert len(set(ids)) == len(ids), "duplicate pool ids"
    fees = [p["fee_percentage"] for p in pools if p["fee_percentage"] is not None]
    data = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc)
                        .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": client.source,
        "calls": client.calls,
        "notes": (
            f"Parameters: {args.pools} Solana pools (4 mandatory examples, "
            "SOL/USDC across DEXes, then large/mid/long-tail reserves, DEX "
            "diversity preferred; spam/offensive tickers filtered); bars are "
            "[ts, rel_open, rel_close, vol_usd], relative price = base in "
            "quote (currency=token), USD volume from currency=usd; bars15 "
            "~8 days, bars1h ~35 days; pair_key alphabetises symbols for "
            "grouping while base/quote and prices keep the pool's real "
            "direction. pool_fee_percentage was "
            + ("null for every pool in this snapshot, so fee tiers in the "
               "product are user scenarios, never guessed."
               if not fees else f"reported for {len(fees)} pool(s) and stored "
               "as reported; scenario fees remain user input.")
            + " Reserve is the reserve at snapshot time; historical "
              "liquidity is not in this file. Attribution: CoinGecko / "
              "GeckoTerminal onchain data."
            + ((" Refresh notes: " + "; ".join(notes)) if notes else "")),
        "pools": pools,
    }
    out = Path(args.out); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, separators=(",", ":")) + "\n")
    print(f"wrote {out}: {len(pools)} pools, {client.calls} calls, "
          f"{out.stat().st_size/1e6:.2f} MB, generated {data['generated_at']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
