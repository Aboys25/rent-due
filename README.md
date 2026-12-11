# Rent Due — the LP break-even stress test

**[Live demo](https://aboys25.github.io/rent-due/) · [Demo video (under 3 minutes)](https://www.youtube.com/watch?v=N9tDWdqDGMM) · No wallet, no key, no login.** The demo reads one labelled snapshot (2026-12-11T10:28:38Z); every number on the page can be recomputed from it with the CLI below.

**A Solana pool can triple and still leave its liquidity provider behind.
Rent Due sends the bill.**

In the 24 hours before our snapshot (2026-12-11T10:28:38Z), Poppy priced in
SOL on PumpSwap rose **+213.99%** — a 3.14× relative move — on **$1,067,440**
of reported volume through a **$54,098** reserve. That is exactly the kind
of pool an APR page would put in lights. Run the arithmetic the other way
round, for a $1,000 full-range deposit:

| | |
|---|---|
| If you had just held the two tokens | **$2,069.94** |
| The LP position, before any fees | **$1,771.97** |
| **Rent due** (impermanent loss, the bill fees must pay) | **$297.97** |
| Break-even fee, believing 100% of reported volume | **1.5380%** |
| Fees at a 0.25% scenario tier | $48.43 → **net −$249.53 vs holding** |
| Reported volume that 0.25% would have needed | $6,566,937 — 6.2× what was reported |
| Turnover | 19.73× the reserve per day (amber flag) |

The price tripled. The rent still wasn't paid. Rent Due exists because the
usual question — *"what APR will this pool pay me?"* — cannot be answered
honestly from the data that actually exists, and the inverse question can:

> **Given what the relative price actually did, and the volume actually
> reported, what fee tier — and how much believable volume — would have had
> to be true for an LP to break even against simply holding?**

![Rent Due: the statement of rent for Poppy/SOL](assets/hero.png)

## Why there is no APR anywhere in this product

We went looking for pool fees first. In our CoinGecko onchain snapshot —
**30 Solana pools across 8 DEXes** (Orca, Raydium CLMM, Meteora, PumpSwap,
HumidiFi, PancakeSwap v3, ZeroFi, Byreal), 157 API calls —
**`pool_fee_percentage` was `null` for 30 out of 30 pools.** Any APR built on
that field would be a guessed fee multiplied by un-audited volume, printed
with two decimal places of false confidence.

So the fee tier in Rent Due is **always your scenario, never our guess**, and
reported volume comes with a haircut dial (100% / 50% / 25% / 10%), because
some reported flow may be wash trading, aggregator-routed, out of your
range, or simply not capturable by the position you are modelling. The
product's job is to show you how much you have to believe — not to believe
it for you.

## Who it is for, and what you do with it

A would-be Solana LP, in the five minutes before depositing. Pick a pool,
set your capital and a window (3h / 24h / 7d / 30d), and you get a statement
of rent: what holding did, what the LP position did before fees, the rent
due, and the break-even fee. Then stress it:

- **Fee slider** — your scenario tier; fees, net vs holding, and the
  reported volume that tier would require update live.
- **Volume haircut** — believe 100%, 50%, 25% or 10% of reported flow.
  Poppy's break-even goes 1.5380% → 3.0760% → 6.1520% → 15.3801%. A lease
  that only works at 100% belief is telling you something.
- **One-sided entry/exit toggle** — entering or leaving with a single asset
  means swapping half the position against the pool. For Poppy that adds
  $9.07 + $28.10 and lifts the rent to $335.14 (break-even 1.7299%). Off by
  default so the headline stays clean; the parts are always shown separately.
- **Turnover flags** — reported volume ÷ reserve, per day. Heuristics,
  labelled as heuristics: >8×/day amber, >25×/day red.
- **Same pair, different landlords** — SOL/USDC exists on 6 of the 8 DEXes
  in the snapshot, so the same relative price move can be billed against
  six very different reserves and flows.
- **The evidence and the fine print** — the actual bars behind the window,
  the arithmetic with your numbers substituted in, and everything the model
  does not know, on the page, not in a footnote of a footnote.

![Stress-testing the lease: fee slider, volume haircut, break-even](assets/stress.png)

## Three pools that make the argument

All figures below are from the shipped snapshot and reproducible with the
CLI commands in this README.

**Poppy/SOL, PumpSwap — the exciting pool that doesn't pay.** Above. Note
what did *not* save it: $1.07M of reported volume in a day is a lot of flow
for a $54k pool, and the break-even fee was still 1.5380% — far above the
tiers most pools charge. Big relative moves bill rent quadratically-ish;
volume pays it back linearly. Excitement is the expensive part.

**SOL/USDC, Orca — the boring pool that does.** Over 7 days SOL fell 14.34%
against USDC on $734,336,228 of reported volume against a $14,156,994
reserve (7.41×/day, no flag). A $10,000 deposit owes just **$27.73** of rent;
the break-even fee is **0.00535%**, and even a 0.05% scenario tier pays
$259.17 — the rent is covered many times over, and it stays covered under
heavy haircuts. Rent Due is not an anti-LP sermon. It is a bill, and some
leases are cheap.

**SOL/USDC, HumidiFi — the pool the flag is for.** Same pair, same day,
nearly the same price move as Orca (−3.88% in 24h, rent on $1,000: $0.19) —
but **$33,592,752** of reported volume through a **$96,041** reserve:
**349.8× per day, red flag.** Believe all of it at a 0.25% tier and the
model dutifully prints $865.43 of fees on a $1,000 deposit in one day. That
number is the product working as intended: it shows you the size of the
claim you are being asked to swallow, next to a red flag and a haircut dial.
A red flag does not prove wash trading — prop-AMM style venues can genuinely
turn over small reserves fast, and the reserve may have been larger during
the window. It proves the now-reserve model is being asked to believe an
extraordinary amount of flow, and you should haircut before you believe any
fee.

![Same pair, different landlords: SOL/USDC across DEXes](assets/compare.png)

**And the exhibit we did not plan: SCHRO/SOL drained mid-build.** When we
first screened pools on the morning of 2026-12-11, SCHRO/SOL on PumpSwap
held about **$159,386** (observed ~10:10Z, verified with a separate call).
By the snapshot at 10:28:38Z its reserve was **$0.0058** — a pool created
that same morning (07:20:10Z), with $16.3M of reported 24h volume and 43,173
transactions, emptied in minutes while we were building the tool. We kept it
in the snapshot with its real numbers instead of silently swapping it out,
and the engine **refuses to stress-test a reserve under $1**: a now-share
model would hand you ~100% of an empty pool and print nonsense with a
straight face. It is in the UI as what it is — a drained exhibit. If a
break-even tool can't say "this pool is gone, no number for you", its other
numbers aren't worth much either.

![SCHRO/SOL: the drained exhibit — the engine refuses to invent a break-even](assets/drained.png)

## Run it from a clean clone

No build step, no dependencies, no API key, no wallet. Python 3 standard
library and a browser.

```bash
# 1. The app (static; reads the shipped snapshot in docs/data.json)
python3 -m http.server 8000 --directory docs
#    → http://localhost:8000

# 2. Audit any number the UI shows, straight from the snapshot (JSON out)
python3 rentdue.py --list
python3 rentdue.py --pool poppy --capital 1000 --window 24h --fee-pct 0.25
python3 rentdue.py --pool poppy --capital 1000 --window 24h --fee-pct 0.25 --haircut 0.1
python3 rentdue.py --pool Czfq3x --capital 10000 --window 7d --fee-pct 0.05
python3 rentdue.py --pool schro --capital 1000 --window 3h   # refuses, on purpose

# 3. Tests (26, stdlib unittest)
python3 -m unittest discover -s tests -v

# 4. Refresh the snapshot yourself — keyless by default
python3 scripts/refresh_snapshot.py                  # GeckoTerminal public API
COINGECKO_API_KEY=... python3 scripts/refresh_snapshot.py --transport env
```

`--pool` takes a pool id, an address, or any unique substring. Fees on the
CLI are in percent (`0.25` = 0.25%); `--haircut` is the fraction of reported
volume you believe (`1`, `0.5`, `0.25`, `0.1`); `--one-sided` adds the
entry/exit swap losses. Impossible break-evens come back as `null` with a
reason — no volume means no fee tier saves you, and the CLI will not print a
fake number to fill the field.

The refresh script is deliberately polite: a delay between calls, a hard
call cap (220 by default), and **HTTP 429 stops the whole run immediately**
— no retry loop, no working around a rate limit, and no half-written
snapshot. Keyless mode uses the public GeckoTerminal API with slower pacing
and skips the Analyst megafilter screens (they don't exist keyless), so a
keyless refresh curates from the trending/SOL-pool lists and may pick a
somewhat different 30. With your own key in the environment
(`--transport env`, see `.env.example`) it uses the CoinGecko Pro onchain
API; the key is sent as a header, never printed, never written to disk. The
shipped snapshot was made through a local helper CLI for the same reason:
the key never touched this repository. Every snapshot records when it was
generated, from what, with which parameters, and exactly how many calls it
cost — check the header of `docs/data.json`.

## How the CoinGecko API is used

CoinGecko onchain data is the entire evidence base; there is no other data
source and nothing is scraped. `scripts/refresh_snapshot.py` uses:

- **`networks/solana/pools/{address}`** — pool detail: reserve in USD,
  24h volume and transactions, creation time, base/quote tokens, DEX, and
  `pool_fee_percentage` (the field that was `null` 30/30 and shaped the
  whole product; we store it as reported, so if it ever populates, the
  snapshot will show it).
- **`networks/solana/pools`** and **`networks/solana/tokens/{SOL mint}/pools`**
  — candidate lists, sorted by 24h volume.
- **`pools/megafilter`** (Analyst; skipped keyless) — reserve-band screens
  so the demo set spans large, mid and long-tail pools instead of thirty
  copies of the same whale: $1M–$250M, $100k–$1M and $10k–$120k, each with
  volume floors and a minimum pool age.
- **`networks/solana/pools/{address}/ohlcv/{minute|hour}`** — the bars the
  model runs on, and this is where the care went. Each timeframe is fetched
  **twice**: `currency=token&token=base` for the relative price (base priced
  in quote, because impermanent loss is about the pair, not about dollars)
  and `currency=usd` for volume — the volume field of a token-currency
  response is denominated in the quote token, not USD, and mixing the two
  up would silently corrupt every fee number. Bars are joined on timestamp
  and stored as `[ts, rel_open, rel_close, vol_usd]`: 15-minute bars for
  ~8 days, hourly bars for ~35 days.

Curation is stated in the snapshot header, not hidden: four pools that
motivated the project are always included (including SCHRO, dead or alive),
then SOL/USDC across DEXes, then a reserve spread with DEX diversity
preferred. Spam/offensive tickers are filtered out of the demo set,
non-mandatory pools must be at least 48 hours old and inside sane reserve
bounds (that filter exists because of a real $551B "reserve" row), and a
pool with no usable window is skipped with a note. The app itself makes
**zero live API calls** — it reads one labelled, timestamped snapshot, so
every number a judge sees is the number in this README, and the CLI can
re-derive it offline.

## How Solana is used

Solana is not a logo on this project; it is the subject. Every pool is a real
Solana pool — real addresses, real DEXes, real reserves and bars — and the
product only makes sense because of how Solana liquidity actually behaves:

- **Long-tail pools move violently and die young.** A PumpSwap pool created
  on 2026-12-07 tripled against SOL in a day (Poppy); another created at
  07:20Z was empty by 10:28Z the same morning (SCHRO). On a chain where a
  pool's whole life can be three hours, "30-day APR" is a category error,
  and window honesty (below) is a feature, not a detail.
- **The same pair trades everywhere at once.** SOL/USDC on Orca, Raydium
  CLMM, Meteora, PancakeSwap v3, ZeroFi and HumidiFi means the LP's real
  decision is often *which landlord*, not *which pair* — same rent, wildly
  different reserves, flows and believability. That comparison is a
  first-class view.
- **Venue types differ, and we say so.** The snapshot spans constant-product
  pools, CLMMs (Orca, Raydium CLMM, PancakeSwap v3), Meteora, and
  prop-AMM-style venues (HumidiFi, ZeroFi) whose small reserves and huge
  reported flow are exactly what turnover flags and haircuts are for.
- **SOL is the quote asset of the long tail**, so relative price (token in
  SOL), not USD price, is the right input — your IL doesn't care what SOL
  did against the dollar, and neither does the model.

What Rent Due deliberately does **not** do on Solana: no wallet connection,
no signing, no deposits, no transactions of any kind. It is a read-only
stress test you run *before* you touch a wallet. Pool addresses are shown so
you can verify every pool on-chain yourself.

## The model, exactly

One model, labelled everywhere it appears: **full-range constant-product
(x·y=k), endpoint IL, now-reserve share.** The same arithmetic lives in
`rentdue.py` (the auditable engine) and `docs/app.js` (the UI); the CLI
exists so you never have to trust the browser.

```
r            relative price ratio over the window: base priced in quote,
             open of the first bar → close of the last bar
C            capital deposited (USD, split 50/50 at entry spot)
R            pool reserve NOW (USD, at snapshot time)
HODL         C · (1 + r) / 2
LP           C · √r                        (before any fees)
rent due     HODL − LP                     (endpoint IL, ≥ 0)
share        C / (R + C)
V            reported USD volume over the window (sum of bar volumes)
h            haircut ∈ (0, 1]; effective volume = V · h
break-even fee            rent / (share · V · h)
fees at scenario tier f   share · V · h · f
net vs holding            fees − rent
reported volume required  rent / (share · f · h)
turnover                  V / R, normalised per day by the ACTUAL bar span
```

One-sided costs (optional, default off): swapping `x` USD into one side of
a constant-product pool whose side is `Q = R/2` loses `x²/(Q + x)` against
spot. Entry uses `x = C/2`, exit uses `x = LP/2`, both against the current
reserve — a stated simplification, since the reserve at the real entry/exit
moments is not in the snapshot. When on, rent = IL + entry + exit and the
parts are reported separately.

Windows: 3h and 24h from 15-minute bars, 7d and 30d from hourly bars. A
window is only offered when the bars inside it span **at least 80%** of it;
the actual span and bar count are always reported, and a young pool is never
forced to pretend it has a 30-day history. In the shipped snapshot that
means 29/30 pools usable at 3h and 24h, 28/30 at 7d, 25/30 at 30d — the
missing ones are young or dead, and the UI says which.

### Assumptions and limits — the fine print, in full

- **Full-range constant-product, even for CLMM/DLMM pools.** A concentrated
  position earns more fees while in range and suffers more IL, and earns
  nothing out of range; modelling that honestly needs tick/bin liquidity
  distributions the snapshot doesn't contain. So Rent Due bills every pool
  on the same full-range lease and labels it. Read CLMM/DLMM results as a
  baseline to argue with, not as your position.
- **Reserve is now-reserve.** Historical liquidity is not in the data, so
  your share `C/(R+C)` uses the reserve at snapshot time. If the pool was
  bigger during the window, your real share (and fees) were smaller; if it
  grew into the snapshot, the reverse. This is the model's largest known
  simplification, and it is printed next to the share in the UI.
- **The fee tier is a scenario.** Protocol fee cuts, dynamic/surge fees,
  referral splits and fee-tier changes mid-window are all outside the model,
  as are rewards and incentives — a pool paying emissions may be worth it
  for reasons this bill doesn't capture, and we don't pretend otherwise.
- **Reported volume may not be real or capturable.** Wash trading,
  aggregator routing, out-of-range flow, and flow your position wouldn't
  have touched are why the haircut exists and why turnover flags are loud.
  The flags are heuristics (>8×/day amber, >25×/day red), not verdicts:
  prop-AMM venues and a reserve that shrank after the flow can both trip
  them innocently.
- **Endpoint IL only.** The path between the first open and the last close
  doesn't change endpoint IL, but it does change when fees were earned and
  what a rebalancer would have done. No rebalancing, no compounding of fees
  into the position, no auto-compound vaults.
- **The last bar may be partial.** Windows end at the close of the last bar
  in the snapshot; if that bar was still forming at refresh time, its volume
  is understated and its close is a moment, not a settlement.
- **No gas, priority fees, MEV/sandwiching, slippage beyond the one-sided
  toggle, or taxes.** On Solana these are usually small next to IL in the
  long tail — but "usually" is doing work in that sentence, and for small
  capital in fast pools they are not nothing.
- **Relative price follows the pool's own base/quote direction.** A USDC/SOL
  pool and a SOL/USDC pool have reciprocal `r` and identical IL economics;
  pair grouping alphabetises symbols for display only.
- **Snapshot, not a feed.** Numbers are as of 2026-12-11T10:28:38Z and the
  page says so. Pools will have moved, grown and died since. Refresh the
  snapshot if you want today's rent — and expect different exhibits.

### What this does not claim

- Not an APR, a yield forecast, or a prediction. Every window is *what
  already happened*, billed after the fact. The next window owes you nothing.
- Not financial advice, and not a recommendation to LP or not LP anywhere.
- Not a wash-trading detector. Flags say "haircut before believing", full stop.
- Not a simulation of your actual CLMM/DLMM position, your range, or your
  rewards.
- No profit is promised, implied, or backtested into existence. If the bill
  says a lease was cheap last week, that is history, not an offer.

![The evidence: the actual bars behind the bill](assets/evidence.png)

## Screenshots

| | |
|---|---|
| ![Statement of rent](assets/hero.png) | ![Stress test](assets/stress.png) |
| ![Evidence](assets/evidence.png) | ![Same pair, different landlords](assets/compare.png) |
| ![The drained exhibit](assets/drained.png) | ![On a phone](assets/phone.png) |

Phone stress view: [assets/phone-stress.png](assets/phone-stress.png). All
screenshots are the real app on the shipped snapshot — no mock data, no
retouched numbers.

## Repository layout

```
rentdue.py                  the engine + audit CLI (stdlib only)
tests/test_rentdue.py       26 tests: model, windows, flags, refusals
scripts/refresh_snapshot.py CoinGecko/GeckoTerminal snapshot builder
docs/                       the static app (index.html, style.css, app.js)
docs/data.json              the labelled snapshot: 30 pools, 157 calls, 2026-12-11T10:28:38Z
assets/                     real screenshots
.env.example                optional key for --transport env (no real key, ever)
```

Token names are attacker-controlled text, so the UI strips control/bidi/
zero-width characters and only ever inserts them with `textContent`. There
are no trackers, no external fonts or scripts, and no network calls beyond
loading `data.json` from the same directory.

## Built during the hackathon

Rent Due was designed and built during the Superteam Long Tail hackathon
(Trading & Financial Markets track) — the SCHRO pool draining mid-build is
about as timestamped as provenance gets. It is **AI-assisted**: AI coding
tools were used for implementation and drafting under human direction, with
the model, the honesty rules (never guess the fee, refuse drained pools,
label every heuristic) and every shipped number checked against the
snapshot and the test suite. The snapshot pipeline is shared infrastructure
with the author's other Long Tail entries; the product, model and interface
are this project's own.

## Attribution and license

Onchain pool, price and volume data: **CoinGecko / GeckoTerminal** — thank
you for the API, including the `null` that started this. Code is MIT
licensed (see `LICENSE`). Pool and DEX names belong to their owners; nothing
here is endorsed by them, and no pool was harmed — one of them, admittedly,
did not survive the morning on its own.
