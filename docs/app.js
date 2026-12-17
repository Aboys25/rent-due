'use strict';
/* Rent Due — the LP break-even stress test.
   CoinGecko does not publish these pools' fees (the fee field was null on
   every Solana pool sampled), so nothing here guesses a fee or an APR.
   The model below is the whole product; the fine print in index.html says
   what it does not know. All data comes from one labelled snapshot. */

const WINDOWS = {
  '3h':  { seconds: 3 * 3600,      bars: 'bars15', barSeconds: 900,  label: '3 hours',  barLabel: '15-minute bars' },
  '24h': { seconds: 24 * 3600,     bars: 'bars15', barSeconds: 900,  label: '24 hours', barLabel: '15-minute bars' },
  '7d':  { seconds: 7 * 86400,     bars: 'bars1h', barSeconds: 3600, label: '7 days',   barLabel: 'hourly bars' },
  '30d': { seconds: 30 * 86400,    bars: 'bars1h', barSeconds: 3600, label: '30 days',  barLabel: 'hourly bars' },
};
const DEX_NAMES = {
  pumpswap: 'PumpSwap', orca: 'Orca', raydium: 'Raydium', 'raydium-clmm': 'Raydium CLMM',
  meteora: 'Meteora', humidifi: 'HumidiFi', zerofi: 'ZeroFi', byreal: 'Byreal',
  'pancakeswap-v3-solana': 'PancakeSwap v3',
};

/* ---------- untrusted text ---------- */
// Token names are attacker-controlled: strip control chars, bidi overrides
// and zero-width tricks, then only ever insert with textContent.
const UNSAFE = /[\u0000-\u001F\u007F-\u009F\u200B-\u200F\u202A-\u202E\u2060-\u2069\uFEFF]/g;
const clean = s => String(s == null ? '' : s).replace(UNSAFE, '').trim();
const dexName = d => DEX_NAMES[clean(d)] || clean(d) || 'unknown DEX';

/* ---------- formatting ---------- */
const nf = (v, d = 2) => v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
const money = v => (v == null || !isFinite(v)) ? '—' : (v < 0 ? '−$' : '$') + nf(Math.abs(v));
function compact(v) {
  if (v == null || !isFinite(v)) return '—';
  const a = Math.abs(v), s = v < 0 ? '−$' : '$';
  if (a >= 1e12) return s + nf(a / 1e12, 2) + 'T';
  if (a >= 1e9)  return s + nf(a / 1e9, 2) + 'B';
  if (a >= 1e6)  return s + nf(a / 1e6, 2) + 'M';
  if (a >= 1e4)  return s + nf(a / 1e3, 1) + 'k';
  return money(v);
}
function pct(v) {                       // fee percentages, honest at tiny sizes
  if (v == null || !isFinite(v)) return '—';
  if (v === 0) return '0%';
  if (v >= 10) return nf(v, 1) + '%';
  if (v >= 0.01) return v.toFixed(4).replace(/0+$/, '').replace(/\.$/, '') + '%';
  if (v >= 0.00001) return v.toFixed(6).replace(/0+$/, '').replace(/\.$/, '') + '%';
  return '<0.00001%';
}
// Break-evens print at the audit CLI's precision, trailing zeros and all:
// 1.5380% on the page must be 1.5380% in `python3 rentdue.py`, not 1.538%.
const bePct = v => (v == null || !isFinite(v)) ? '—'
  : v >= 0.01 ? v.toFixed(4) + '%' : pct(v);
const isDrained = p => !(+p.reserve_usd >= 1);   // the engine refuses reserve < $1
const reserveText = p => isDrained(p) ? '$' + (+p.reserve_usd).toFixed(4) : compact(p.reserve_usd);
const times = v => (v == null || !isFinite(v)) ? '—'
  : '×' + (v >= 100 ? nf(v, 0) : v >= 10 ? nf(v, 1) : nf(v, 2));
function humanSpan(seconds) {
  if (seconds < 5400) return nf(seconds / 60, 0) + ' minutes';
  if (seconds < 48 * 3600) return nf(seconds / 3600, seconds % 3600 ? 1 : 0) + ' hours';
  return nf(seconds / 86400, seconds % 86400 ? 1 : 0) + ' days';
}
const utc = ts => new Date(ts * 1000).toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
const shortAddr = a => { a = clean(a); return a.length > 14 ? a.slice(0, 6) + '…' + a.slice(-6) : a; };

/* ---------- the model (mirrors the Python engine exactly) ---------- */
function normTs(ts) {
  if (typeof ts === 'string') { const p = Date.parse(ts); return isNaN(p) ? NaN : p / 1000; }
  return ts > 1e12 ? ts / 1000 : ts;
}
function sortedBars(pool, key) {
  return (pool[key] || [])
    .map(b => [normTs(b[0]), +b[1], +b[2], +b[3]])
    .filter(b => isFinite(b[0]) && b[1] > 0 && b[2] > 0 && isFinite(b[3]))
    .sort((a, b) => a[0] - b[0]);
}
// Cut exactly like rentdue.py's select_window, so every number on this page
// audits clean against the CLI: the window ends at the CLOSE of the last bar
// (end = last ts + bar seconds), bars starting inside it are taken
// (24h = 96 bars, 7d = 168), span = end - first bar. A window exists only
// if the bars actually cover >=80% of it; the actual span is always shown.
// Same gapped-window rule as the CLI: an internal gap over 3 bars makes the
// window unavailable, so the page never prices what the audit CLI refuses.
function windowBars(pool, win) {
  const w = WINDOWS[win], all = sortedBars(pool, w.bars);
  if (!all.length) return { bars: [], span: 0, available: false, gapped: false, all, end: null };
  const end = all[all.length - 1][0] + w.barSeconds;
  const bars = all.filter(b => b[0] >= end - w.seconds);
  const span = bars.length ? end - bars[0][0] : 0;
  // Same eligibility as the Python CLI: an internal gap larger than 3 bars
  // makes the window unavailable even when the endpoints span >=80%.
  const gaps = [];
  for (let i = 1; i < bars.length; i++) gaps.push(bars[i][0] - bars[i - 1][0]);
  const maxGap = gaps.length ? Math.max(...gaps) : 0;
  const gapped = maxGap > 3 * w.barSeconds;
  return { bars, span, end,
           available: bars.length >= 1 && span >= 0.8 * w.seconds && !gapped,
           maxGapSeconds: maxGap, all,
           reason: gapped
             ? `gapped window: largest gap ${maxGap}s is more than 3x the ${w.barSeconds}s bar`
             : null };
}
function compute(pool, win, C, feePct, haircut, costsOn) {
  const { bars, span, available, end } = windowBars(pool, win);
  if (isDrained(pool)) {
    // A drained pool is a finding, not an input (same refusal as the engine):
    // with ~$0 of reserve the now-share model would hand you ~100% of the
    // pool and print nonsense with a straight face. The bars still draw --
    // they are evidence -- but no rent, fee or break-even is computed.
    const chartable = available && bars.length >= 2;
    return { available: false, drained: true, chartable, bars, span,
             barCount: bars.length,
             r: chartable ? bars[bars.length - 1][2] / bars[0][1] : null,
             V: bars.reduce((s, b) => s + b[3], 0),
             firstTs: bars.length ? bars[0][0] : null, lastTs: end };
  }
  if (!available) return { available: false, bars, span, barCount: bars.length };
  const R = +pool.reserve_usd, h = haircut;
  const r = bars[bars.length - 1][2] / bars[0][1];        // last close / first open
  const V = bars.reduce((s, b) => s + b[3], 0);           // reported USD volume
  const hodl = C * (1 + r) / 2;
  const lp = C * Math.sqrt(r);
  const il = hodl - lp;
  const share = C / (R + C);
  let costs = 0, entry = 0, exit = 0;
  if (costsOn) {                                            // one-sided swap cost
    const Q = R / 2, cost = x => x * x / (Q + x);
    entry = cost(C / 2); exit = cost(lp / 2); costs = entry + exit;
  }
  const rentDue = il + costs;
  const breakEvenFeePct = V > 0 ? rentDue / (share * V * h) * 100 : null;
  const fees = share * V * h * feePct / 100;
  const volumeNeeded = feePct > 0 ? rentDue / (share * (feePct / 100) * h) : null;
  const turnoverPerDay = span > 0 && R > 0 ? (V / R) / (span / 86400) : null;
  return {
    available: true, bars, span, barCount: bars.length, r, V, hodl, lp, il,
    share, costs, entry, exit, rentDue, breakEvenFeePct, fees,
    net: fees - rentDue, volumeNeeded, turnoverPerDay,
    turnoverFlag: turnoverPerDay > 25 ? 'red' : turnoverPerDay > 8 ? 'amber' : null,
    firstTs: bars[0][0], lastTs: end, chartable: true,
  };
}

/* ---------- state ---------- */
const $ = id => document.getElementById(id);
const state = { data: null, pools: [], poolIdx: 0, window: '3h', capital: 1000,
                feePct: 0.25, haircut: 1, costsOn: false, comparePair: null };
const pool = () => state.pools[state.poolIdx];
const current = () => compute(pool(), state.window, state.capital, state.feePct, state.haircut, state.costsOn);

/* ---------- the opening case: chosen from the snapshot, never hardcoded ---------- */
function pickOpeningCase() {
  // Editorial opening case, verified against the snapshot at load, never
  // hardcoded numbers: Poppy/SOL tripled in 24h and its rent is not covered
  // even if every reported dollar of volume is real. (The pool we first
  // built this page around drained to under a cent while we were building
  // it -- it is in the list as an exhibit, and it is never billed.)
  const poppy = state.pools.findIndex(p =>
    clean(p.id) === 'pumpswap-poppy-sol-gr2fb1' ||
    /poppy/i.test(clean(p.pair_key) + ' ' + clean(p.name)));
  if (poppy >= 0 && !isDrained(state.pools[poppy])) {
    const c = compute(state.pools[poppy], '24h', 1000, 0.25, 1, false);
    if (c.available && Math.abs(c.r - 1) >= 0.35) return { poolIdx: poppy, window: '24h' };
  }
  let best = null;
  state.pools.forEach((p, i) => {
    if (isDrained(p) || !(p.reserve_usd >= 50000)) return;
    for (const w of Object.keys(WINDOWS)) {
      const c = compute(p, w, 1000, 0.25, 1, false);
      if (c.available && c.V > 0 && c.r >= 0.05 && c.r <= 20 &&
          (!best || c.il > best.il)) best = { poolIdx: i, window: w, il: c.il };
    }
  });
  if (best) return best;
  const i = state.pools.findIndex(p => !isDrained(p) && Object.keys(WINDOWS).some(w => windowBars(p, w).available));
  const idx = i >= 0 ? i : 0;
  return { poolIdx: idx, window: Object.keys(WINDOWS).find(w => windowBars(state.pools[idx], w).available) || '3h' };
}

/* ---------- headline, generated from the actual numbers ---------- */
function hookText(c) {
  const span = humanSpan(c.span), r = c.r;
  let move;
  if (r >= 2.7 && r < 3.0) move = `The price almost tripled in ${span}.`;
  else if (r >= 3.0 && r < 3.5) move = `The price more than tripled in ${span}.`;
  else if (r >= 1.85 && r < 2.0) move = `The price almost doubled in ${span}.`;
  else if (r >= 2.0 && r < 2.35) move = `The price more than doubled in ${span}.`;
  else if (r >= 1.35) move = `The price ran ${times(r)} in ${span}.`;
  else if (r <= 0.65) move = `The price fell ${nf((1 - r) * 100, 0)}% in ${span}.`;
  else if (r < 0.97) move = `The price slipped ${nf((1 - r) * 100, 1)}% in ${span}.`;
  else if (r > 1.03) move = `The price climbed ${nf((r - 1) * 100, 1)}% in ${span}.`;
  else move = `The price barely moved in ${span} (${times(r)}).`;
  const tail = c.rentDue < 0.5 ? ' This time, the rent rounds to pennies.'
    : r < 0.97 ? ' The LP owes rent on top of that.'
    : ' The LP still owes rent.';
  return move + tail;
}

/* ---------- rendering ---------- */
function setText(id, text) { $(id).textContent = text; }

function renderBill(c) {
  const p = pool();
  setText('bill-pool', clean(p.name) || clean(p.pair_key));
  setText('bill-dex', dexName(p.dex));
  setText('bill-no', '№ ' + shortAddr(p.address));
  setText('bill-capital', money(state.capital));
  $('cost-row').hidden = !state.costsOn || !c.available;
  if (c.drained) {
    setText('bill-term', 'lease terminated — pool drained');
    setText('price-move', c.r ? `${times(c.r)} in the last ${humanSpan(c.span)} of bars` : '—');
    ['hodl', 'lp', 'rent-due'].forEach(id => setText(id, '—'));
    setText('bill-note',
      `Reserve at snapshot time: ${reserveText(p)}. The engine refuses to stress-test ` +
      `a reserve under $1 — a now-share break-even here would hand you ~100% of an empty ` +
      `pool and call it a number. This bill stays blank on purpose.`);
    const s = $('stamp'); s.textContent = 'DRAINED'; s.className = 'stamp';
    return;
  }
  if (!c.available) {
    setText('bill-term', WINDOWS[state.window].label + ' — not enough history');
    ['price-move', 'hodl', 'lp', 'rent-due'].forEach(id => setText(id, '—'));
    setText('bill-note', 'This pool does not have enough bars in the snapshot to bill that term honestly. Pick a shorter term or another property.');
    const s = $('stamp'); s.textContent = 'NO HISTORY'; s.className = 'stamp quiet';
    return;
  }
  setText('bill-term', `${WINDOWS[state.window].label} term · ${humanSpan(c.span)} of bars`);
  setText('price-move', `${times(c.r)}  (${c.r >= 1 ? '+' : '−'}${nf(Math.abs(c.r - 1) * 100, 1)}%)`);
  setText('hodl', money(c.hodl));
  setText('lp', money(c.lp));
  if (state.costsOn) setText('costs', money(c.costs));
  setText('rent-due', money(c.rentDue));
  setText('bill-note',
    `Impermanent loss ${money(c.il)}${state.costsOn ? ` + one-sided costs ${money(c.costs)}` : ''} ` +
    `on a ${money(state.capital)} deposit — ${nf(c.rentDue / state.capital * 100, 1)}% of the deposit, ` +
    `before a single cent of fees. Your ${pct(state.feePct)} scenario at ` +
    `${nf(state.haircut * 100, 0)}% believed volume ` +
    (c.net >= 0 ? `would cover it by ${money(c.net)} — if both the tier and the volume are real.`
                : `leaves ${money(-c.net)} still owing.`));
  const s = $('stamp');
  if (c.rentDue < 0.5) { s.textContent = 'PENNIES'; s.className = 'stamp quiet'; }
  else if (c.net >= 0) { s.textContent = 'COVERED*'; s.className = 'stamp covered'; }
  else { s.textContent = 'PAST DUE'; s.className = 'stamp'; }
}

function renderHero(c) {
  const p = pool(), h1 = $('hook-line');
  h1.textContent = '';
  if (c.drained) {
    h1.textContent = 'This one drained while we were building the page.';
    const sub = $('hook-sub'); sub.textContent = '';
    const strong = document.createElement('strong');
    strong.textContent = `${clean(p.name)} · ${dexName(p.dex)}`;
    sub.append(strong, document.createTextNode(
      ` — the pool this page was first built around. Minutes before this snapshot it held ` +
      `roughly $159k of reserve (verified by the data team as it went); at snapshot time ` +
      `it holds ${reserveText(p)}, with ${compact(p.volume_h24_usd)} of 24h volume still ` +
      `on the books${c.r ? ` and bars showing ${times(c.r)} in its last ${humanSpan(c.span)}` : ''}. ` +
      `We kept it in the snapshot with its real numbers instead of silently replacing it — ` +
      `and we refuse to bill rent on an empty property.`));
    return;
  }
  if (!c.available) {
    h1.textContent = 'Not enough history to bill this one.';
    setText('hook-sub', `${clean(p.name)} on ${dexName(p.dex)} is too young in this snapshot ` +
      `for a ${WINDOWS[state.window].label} term. We would rather say so than invent bars.`);
    return;
  }
  const text = hookText(c), cut = text.lastIndexOf('rent');
  if (cut > 0 && c.rentDue >= 0.5) {
    h1.append(document.createTextNode(text.slice(0, cut)));
    const w = document.createElement('span'); w.className = 'rent-word';
    w.textContent = text.slice(cut); h1.append(w);
  } else h1.textContent = text;
  const sub = $('hook-sub'); sub.textContent = '';
  const strong = document.createElement('strong');
  strong.textContent = `${clean(p.name)} · ${dexName(p.dex)}`;
  sub.append(strong, document.createTextNode(
    ` — a ${money(state.capital)} full-range position over the last ${humanSpan(c.span)} of bars ` +
    `ends ${money(c.rentDue)} behind simply holding. Reported volume was ${compact(c.V)} ` +
    `against a ${compact(p.reserve_usd)} reserve. The break-even fee is ${bePct(c.breakEvenFeePct)}` +
    `${state.haircut < 1 ? ` if only ${nf(state.haircut * 100, 0)}% of that volume is real` : ' if every reported dollar of it is real'}.`));
}

function renderContrast() {
  const el = $('contrast-line');
  const i = state.pools.findIndex(p => clean(p.dex) === 'orca' && clean(p.pair_key) === 'SOL/USDC');
  if (i < 0 || i === state.poolIdx || isDrained(pool())) { el.hidden = true; return; }
  const p = state.pools[i], c = compute(p, '7d', 10000, 0.25, 1, false);
  if (!c.available) { el.hidden = true; return; }
  el.hidden = false; el.textContent = '';
  const b = document.createElement('strong'); b.textContent = 'The contrast: ';
  el.append(b, document.createTextNode(
    `${clean(p.name)} on Orca, the deepest pool in this snapshot (${compact(p.reserve_usd)}), ` +
    `bills a $10,000 deposit just ${money(c.rentDue)} over 7 days — break-even ` +
    `${bePct(c.breakEvenFeePct)}. Same lease form, different planet. Pick it below and ` +
    `watch the sliders stop mattering.`));
}

function renderFlag(c) {
  const el = $('turnover-flag');
  if (c.drained) {
    el.hidden = false; el.className = 'flag red'; el.textContent = '';
    const big = document.createElement('span'); big.className = 'flag-big';
    big.textContent = `⚠ Reserve ${reserveText(pool())} — exhibit, not a lease.`;
    el.append(big, document.createTextNode(
      'No rent, no break-even, no fee scenario is computed for a drained pool, here or in ' +
      'the audit CLI (rentdue.py returns "pool drained; a now-reserve break-even would be ' +
      'fiction"). If a dashboard still shows you an APR for this pool, that is the whole ' +
      'reason this page exists. Pick another property to stress-test.'));
    return;
  }
  if (!c.available || !c.turnoverFlag) { el.hidden = true; return; }
  el.hidden = false; el.className = 'flag ' + c.turnoverFlag; el.textContent = '';
  const big = document.createElement('span'); big.className = 'flag-big';
  big.textContent = c.turnoverFlag === 'red'
    ? `⚠ Turnover ${times(c.turnoverPerDay)}/day pace — do not take this volume at face value.`
    : `Turnover ${times(c.turnoverPerDay)}/day pace — brisk enough to question.`;
  el.append(big, document.createTextNode(
    `${compact(c.V)} of reported volume through a ${compact(pool().reserve_usd)} reserve in ` +
    `${humanSpan(c.span)}. That can mean a genuinely frantic pool, a reserve that was much ` +
    `larger during the move, wash trading, or all three. Heuristic flag (>8×/day amber, ` +
    `>25×/day red), not proof — try the 25% or 10% volume haircut before believing the fees.`));
}

function renderResults(c) {
  const ids = ['be-fee', 'fees', 'net', 'vol-needed', 'turnover', 'share'];
  if (!c.available) {
    ids.forEach(id => { setText(id, '—'); $(id).className = 'result-value'; });
    setText('net-note', c.drained ? 'pool drained — nothing here is computed' : 'no billable term selected');
    setText('fees-sub', ''); setText('vol-needed-sub', '');
    return;
  }
  setText('be-fee', bePct(c.breakEvenFeePct));
  setText('be-fee-sub', state.haircut < 1
    ? `the tier that covers the rent if ${nf(state.haircut * 100, 0)}% of reported volume is real`
    : 'the tier that would exactly cover the rent, at full reported volume');
  setText('fees', money(c.fees));
  setText('fees-sub', `at your ${pct(state.feePct)} scenario on ${compact(c.V * state.haircut)} of believed volume`);
  const net = $('net');
  net.textContent = (c.net >= 0 ? '+' : '−') + money(Math.abs(c.net)).replace('−', '');
  net.className = 'result-value ' + (c.net >= 0 ? 'pos' : 'neg');
  setText('net-note', c.rentDue < 0.005 ? 'there was essentially no rent to cover'
    : c.net >= 0 ? `covers the rent by ${money(c.net)} — in this scenario, in a window that already happened`
    : `short by ${money(-c.net)} — the landlord keeps the difference`);
  setText('vol-needed', compact(c.volumeNeeded));
  setText('vol-needed-sub', c.volumeNeeded == null ? '' :
    `${money(c.volumeNeeded)} reported, vs ${compact(c.V)} actually reported ` +
    `(${c.V > 0 ? nf(c.volumeNeeded / c.V * 100, 0) : '—'}% of it) at a ${pct(state.feePct)} fee`);
  const t = $('turnover');
  t.textContent = times(c.turnoverPerDay) + '/day';
  t.className = 'result-value' + (c.turnoverFlag ? ' flag-' + c.turnoverFlag : '');
  setText('share', c.share >= 0.0001 ? nf(c.share * 100, c.share >= 0.01 ? 2 : 4) + '%' : pct(c.share * 100));
  setText('share-sub', `${money(state.capital)} against today's ${compact(pool().reserve_usd)} reserve — historical liquidity is unknown`);
}

function renderBars(c) {
  const wrap = $('outcome-bars'); wrap.textContent = '';
  if (!c.available) { wrap.textContent = c.drained ? 'Drained. Held it or leased it, the property is empty — no outcome bars are drawn from a $0 reserve.' : 'No billable term — nothing to compare yet.'; return; }
  const rows = [
    ['Just held it (HODL)', c.hodl, 'hodl'],
    ['LP, before fees', c.lp - (state.costsOn ? c.costs : 0), 'lp'],
    [`LP + fees (${pct(state.feePct)} scenario)`, c.lp - (state.costsOn ? c.costs : 0) + c.fees, 'lpfees'],
  ];
  const max = Math.max(...rows.map(r => r[1]), 1);
  for (const [label, v, cls] of rows) {
    const row = document.createElement('div'); row.className = 'bar-row';
    const top = document.createElement('div'); top.className = 'bar-top';
    const l = document.createElement('span'); l.textContent = label;
    const b = document.createElement('b'); b.textContent = money(v);
    top.append(l, b);
    const track = document.createElement('div'); track.className = 'bar-track';
    const fill = document.createElement('div'); fill.className = 'bar-fill ' + cls;
    fill.style.width = Math.max(0, Math.min(100, v / max * 100)) + '%';
    track.append(fill); row.append(top, track); wrap.append(row);
  }
}

function renderMeter(c) {
  const lo = Math.log10(0.0001), hi = Math.log10(10);
  const pos = v => Math.max(0, Math.min(100, (Math.log10(Math.max(v, 1e-9)) - lo) / (hi - lo) * 100)) + '%';
  $('meter-you').style.left = pos(state.feePct);
  const be = $('meter-be');
  if (!c.available || !(c.breakEvenFeePct > 0)) {
    be.style.display = 'none';
    setText('meter-note', c.drained ? 'Drained pool: there is no break-even line, and inventing one would be the exact sin this page is about.'
      : c.available ? 'No rent due, so there is no break-even line to cross.'
      : 'No billable term selected.');
    return;
  }
  be.style.display = ''; be.style.left = pos(c.breakEvenFeePct);
  setText('meter-note',
    `Break-even ${bePct(c.breakEvenFeePct)} vs your ${pct(state.feePct)} scenario (log scale). ` +
    (state.feePct >= c.breakEvenFeePct
      ? 'Your scenario is past the line — now ask whether the volume and the tier are both believable.'
      : 'Your scenario is short of the line. Drag the fee slider until it crosses, then judge that tier.'));
}

function renderChart(c) {
  const canvas = $('chart'), dpr = window.devicePixelRatio || 1;
  const W = canvas.clientWidth || 720, H = 320;
  canvas.width = W * dpr; canvas.height = H * dpr; canvas.style.height = H + 'px';
  const g = canvas.getContext('2d'); g.scale(dpr, dpr); g.clearRect(0, 0, W, H);
  g.font = '11px ui-monospace, Menlo, Consolas, monospace';
  if (!c.chartable) {
    g.fillStyle = '#6d5f4b'; g.font = '15px Georgia, serif';
    g.fillText(c.drained ? 'Drained — no billable term to draw.'
                         : 'Not enough bars in the snapshot to draw this term.', 16, H / 2);
    setText('chart-foot', ''); canvas.setAttribute('aria-label', 'No chart: not enough history.');
    return;
  }
  const bars = c.bars, p0 = bars[0][1];
  const rel = bars.map(b => b[2] / p0);
  const padL = 52, padR = 64, padT = 18, volH = 62, priceH = H - padT - volH - 30;
  const x = i => padL + (W - padL - padR) * (bars.length === 1 ? 0 : i / (bars.length - 1));
  let lo = Math.min(1, ...rel), hi = Math.max(1, ...rel);
  const pad = (hi - lo || 0.1) * 0.12; lo -= pad; hi += pad;
  const y = v => padT + priceH * (1 - (v - lo) / (hi - lo));
  // grid + labels
  g.strokeStyle = '#e2d5b8'; g.fillStyle = '#6d5f4b'; g.lineWidth = 1;
  const gridVals = [lo + pad, 1, hi - pad].filter((v, i, a) =>
    i === 1 || Math.abs(y(v) - y(1)) > 16);
  for (const v of gridVals) {
    g.beginPath(); g.moveTo(padL, y(v)); g.lineTo(W - padR, y(v)); g.stroke();
    g.textAlign = 'right'; g.fillText('×' + nf(v, 2), padL - 6, y(v) + 4);
  }
  g.strokeStyle = '#1d1710'; g.setLineDash([4, 4]);
  g.beginPath(); g.moveTo(padL, y(1)); g.lineTo(W - padR, y(1)); g.stroke(); g.setLineDash([]);
  // volume bars
  const maxV = Math.max(...bars.map(b => b[3]), 1), bw = Math.max(1.5, (W - padL - padR) / bars.length * 0.72);
  g.fillStyle = 'rgba(185,138,46,.55)';
  bars.forEach((b, i) => {
    const h = volH * b[3] / maxV;
    g.fillRect(x(i) - bw / 2, padT + priceH + 14 + (volH - h), bw, h);
  });
  g.fillStyle = '#6d5f4b'; g.textAlign = 'right';
  g.fillText('vol', padL - 6, padT + priceH + 14 + volH);
  g.textAlign = 'left'; g.fillText(compact(maxV) + ' max/bar', padL + 2, padT + priceH + 10);
  // price line
  g.strokeStyle = '#1d1710'; g.lineWidth = 2.4; g.beginPath();
  g.moveTo(x(0), y(1));
  rel.forEach((v, i) => g.lineTo(x(i), y(v)));
  g.stroke();
  const ex = x(bars.length - 1), ey = y(rel[rel.length - 1]);
  g.fillStyle = '#a91f16'; g.beginPath(); g.arc(ex, ey, 4.5, 0, 7); g.fill();
  g.font = 'bold 14px ui-monospace, Menlo, Consolas, monospace'; g.textAlign = 'left';
  g.fillText(times(c.r), ex + 9, Math.max(16, Math.min(H - 8, ey + 5)));
  g.fillStyle = '#6d5f4b'; g.font = '11px ui-monospace, Menlo, Consolas, monospace';
  g.fillText(utc(c.firstTs).slice(5, 16), padL, H - 4);
  g.textAlign = 'right'; g.fillText(utc(c.lastTs).slice(5, 16), W - padR, H - 4);
  setText('chart-foot',
    `${clean(pool().name)} · ${dexName(pool().dex)} · ${c.barCount} ${WINDOWS[state.window].barLabel} · ` +
    `${utc(c.firstTs)} → ${utc(c.lastTs)}\nRelative price = base in quote (first open ×1.00). ` +
    (c.drained ? 'Volume is reported USD per bar. The reserve behind these bars is now ' +
                 reserveText(pool()) + ' — evidence only, no stress test.'
               : 'Volume is reported USD per bar, before your haircut.'));
  canvas.setAttribute('aria-label',
    `Relative price moved ${times(c.r)} over ${humanSpan(c.span)} with ${compact(c.V)} reported volume.`);
}

function renderArithmetic(c) {
  if (!c.available) { setText('arithmetic', c.drained ? 'Refused, same as rentdue.py: reserve under $1 at snapshot time -- pool drained; a now-reserve break-even would be fiction.' : 'No billable term selected.'); return; }
  const p = pool(), C = state.capital, h = state.haircut;
  setText('arithmetic', [
    `r            = last close / first open          = ${c.r.toFixed(6)}`,
    `HODL         = C(1+r)/2                         = ${money(C)} × ${(1 + c.r).toFixed(4)}/2 = ${money(c.hodl)}`,
    `LP           = C√r                              = ${money(C)} × ${Math.sqrt(c.r).toFixed(4)} = ${money(c.lp)}`,
    `IL           = HODL − LP                        = ${money(c.il)}`,
    ...(state.costsOn ? [
    `one-sided    = x²/(Q+x), Q = reserve/2          entry ${money(c.entry)} + exit ${money(c.exit)} = ${money(c.costs)}`] : []),
    `rent due     = IL${state.costsOn ? ' + costs' : ''}                            = ${money(c.rentDue)}`,
    `share        = C/(reserve+C)                    = ${money(C)}/(${compact(p.reserve_usd)}+${money(C)}) = ${(c.share * 100).toFixed(4)}%`,
    `volume       = Σ reported bars × haircut        = ${compact(c.V)} × ${h} = ${compact(c.V * h)}`,
    `break-even   = rent/(share × V × h)             = ${bePct(c.breakEvenFeePct)}`,
    `fees         = share × V × h × fee              = ${money(c.fees)}  at your ${pct(state.feePct)} scenario`,
    `net vs HODL  = fees − rent                      = ${money(c.net)}`,
    `volume need. = rent/(share × fee × h)           = ${c.volumeNeeded == null ? '—' : money(c.volumeNeeded)} reported`,
    `turnover     = (V/reserve)/days                 = ${times(c.turnoverPerDay)}/day pace (heuristic flag >8× amber, >25× red)`,
  ].join('\n'));
}

/* ---------- compare same pair ---------- */
function pairGroups() {
  const m = new Map();
  state.pools.forEach((p, i) => {
    const k = clean(p.pair_key) || clean(p.name);
    if (!m.has(k)) m.set(k, []);
    m.get(k).push(i);
  });
  return m;
}
function renderCompare() {
  const groups = pairGroups();
  const multi = [...groups.entries()].filter(([, v]) => v.length >= 2)
    .sort((a, b) => b[1].length - a[1].length);
  const sel = $('compare-select');
  if (!multi.length) { setText('compare-note', 'No pair appears twice in this snapshot.'); return; }
  if (!state.comparePair || !groups.has(state.comparePair) || groups.get(state.comparePair).length < 2)
    state.comparePair = multi[0][0];
  sel.textContent = '';
  for (const [k, v] of multi) {
    const o = document.createElement('option');
    o.value = k; o.textContent = `${k}  (${v.length} pools)`;
    sel.append(o);
  }
  sel.value = state.comparePair;
  setText('compare-note',
    `${money(state.capital)} · ${WINDOWS[state.window].label} term · ${nf(state.haircut * 100, 0)}% of volume believed` +
    `${state.costsOn ? ' · one-sided costs on' : ''} · sorted by reserve, not ranked`);
  const body = $('compare-body'); body.textContent = '';
  const idxs = [...groups.get(state.comparePair)]
    .sort((a, b) => state.pools[b].reserve_usd - state.pools[a].reserve_usd);
  for (const i of idxs) {
    const p = state.pools[i];
    const c = compute(p, state.window, state.capital, state.feePct, state.haircut, state.costsOn);
    const tr = document.createElement('tr');
    if (i === state.poolIdx) tr.className = 'current';
    const td = (text) => { const d = document.createElement('td'); d.textContent = text; tr.append(d); return d; };
    const first = document.createElement('td');
    const nm = document.createElement('span'); nm.className = 'pool-name'; nm.textContent = clean(p.name);
    const dx = document.createElement('span'); dx.className = 'pool-dex';
    dx.textContent = dexName(p.dex) + ' · ' + shortAddr(p.address) + (i === state.poolIdx ? ' · on the bill now' : '');
    first.append(nm, dx); tr.append(first);
    td(reserveText(p));
    if (!c.available) {
      td('—'); td('—'); td('—'); td('—');
      const note = document.createElement('td');
      const t = document.createElement('span'); t.className = 'tag grey';
      t.textContent = c.drained ? 'drained — reserve under $1, refused' : `not enough history for ${WINDOWS[state.window].label}`;
      if (c.drained) t.className = 'tag red';
      note.append(t); tr.append(note);
    } else {
      td(compact(c.V));
      td(times(c.turnoverPerDay) + '/day');
      td(money(c.rentDue));
      td(bePct(c.breakEvenFeePct));
      const note = document.createElement('td');
      const tags = [];
      if (c.breakEvenFeePct > 5) tags.push(['red', 'out of reach — no plausible tier covers this']);
      if (c.turnoverFlag === 'red') tags.push(['red', 'volume not believable at face value']);
      else if (c.turnoverFlag === 'amber') tags.push(['amber', 'brisk turnover — question the volume']);
      if (c.rentDue < 0.5) tags.push(['grey', 'rent rounds to pennies this term']);
      if (!tags.length) tags.push(['plain', 'nothing to flag — still your scenario, not a promise']);
      for (const [cls, text] of tags) {
        const t = document.createElement('span'); t.className = 'tag ' + cls; t.textContent = text;
        note.append(t);
      }
      tr.append(note);
    }
    const action = document.createElement('td');
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'open-btn'; btn.textContent = 'Bill this one';
    btn.addEventListener('click', () => { selectPool(i); $('stress').scrollIntoView({ behavior: 'smooth' }); });
    action.append(btn); tr.append(action);
    body.append(tr);
  }
}

/* ---------- controls ---------- */
function renderPoolMeta() {
  const p = pool();
  const created = p.pool_created_at ? clean(p.pool_created_at).slice(0, 10) : 'unknown';
  setText('pool-meta',
    `${dexName(p.dex)} · reserve ${reserveText(p)}${isDrained(p) ? ' (DRAINED)' : ''} · 24h volume ${compact(p.volume_h24_usd)}` +
    `${p.tx_h24 != null ? ` · ${nf(p.tx_h24, 0)} tx/24h` : ''}\n` +
    `created ${created} · ${shortAddr(p.address)} · published fee: null (not in the API)`);
}
function refreshPoolOptions() {
  const q = $('pool-search').value.trim().toLowerCase();
  const dex = $('dex-filter').value;
  const sel = $('pool-select'); sel.textContent = '';
  const matches = state.pools.map((p, i) => [p, i]).filter(([p]) =>
    (!dex || clean(p.dex) === dex) &&
    (!q || (clean(p.name) + ' ' + clean(p.pair_key) + ' ' + dexName(p.dex) + ' ' + clean(p.dex))
      .toLowerCase().includes(q)));
  if (!matches.some(([, i]) => i === state.poolIdx)) {
    const o = document.createElement('option');
    o.value = ''; o.textContent = matches.length ? '— pick a pool —' : '— no pool matches —';
    sel.append(o);
  }
  for (const [p, i] of matches) {
    const o = document.createElement('option');
    o.value = String(i);
    o.textContent = isDrained(p) ? `${clean(p.name)} · ${dexName(p.dex)} · DRAINED`
      : `${clean(p.name)} · ${dexName(p.dex)} · ${compact(p.reserve_usd)}`;
    sel.append(o);
  }
  sel.value = matches.some(([, i]) => i === state.poolIdx) ? String(state.poolIdx) : '';
  setText('pool-count', `(${matches.length} of ${state.pools.length} in the snapshot)`);
}
function refreshWindowButtons() {
  document.querySelectorAll('.win-btn').forEach(btn => {
    const w = btn.dataset.window, { available, all } = windowBars(pool(), w);
    btn.disabled = !available;
    btn.setAttribute('aria-pressed', String(state.window === w));
    if (!available) {
      const have = all.length > 1 ? humanSpan(all[all.length - 1][0] - all[0][0]) : 'almost nothing';
      btn.title = `Not enough history: only ${have} of ${WINDOWS[w].barLabel} in the snapshot`;
      btn.setAttribute('aria-label', `${WINDOWS[w].label} — unavailable, only ${have} of bars`);
    } else { btn.title = ''; btn.removeAttribute('aria-label'); }
  });
  const c = windowBars(pool(), state.window);
  setText('window-note', c.available
    ? `Actual coverage: ${humanSpan(c.span)} across ${c.bars.length} ${WINDOWS[state.window].barLabel} ` +
      `(${utc(c.bars[0][0])} → ${utc(c.end)}). A term is only offered when bars cover ≥80% of it.` +
      (isDrained(pool()) ? ' The bars are evidence only — this pool is drained and is not billed.' : '')
    : c.gapped
      ? 'This term is unavailable: the snapshot bars have a gap over 3 bars inside it, so the audit CLI refuses it too.'
      : 'This pool has no term with ≥80% bar coverage in the snapshot. Shorter-lived than the lease, so far.');
}
function render() {
  const c = current();
  renderHero(c); renderContrast(); renderBill(c); renderFlag(c); renderResults(c);
  renderBars(c); renderMeter(c); renderChart(c); renderArithmetic(c);
  renderPoolMeta(); refreshWindowButtons(); renderCompare();
  const empty = $('empty-note');
  empty.hidden = c.available || c.drained;
  if (!c.available) empty.textContent =
    'No bill for this pool and term: the snapshot bars do not cover 80% of it. ' +
    'The controls below still work — pick a term that exists, or another property.';
  document.querySelectorAll('.hair-btn').forEach(b =>
    b.setAttribute('aria-pressed', String(+b.dataset.haircut === state.haircut)));
  setText('fee-value', pct(state.feePct));
}
function selectPool(i) {
  state.poolIdx = i;
  if (!windowBars(pool(), state.window).available) {
    const w = Object.keys(WINDOWS).find(k => windowBars(pool(), k).available);
    if (w) state.window = w;
  }
  const groups = pairGroups(), k = clean(pool().pair_key);
  if (groups.get(k) && groups.get(k).length >= 2) state.comparePair = k;
  refreshPoolOptions(); render();
}

const sliderToFee = v => 0.01 * Math.pow(500, v / 1000);       // 0.01% … 5%, log
const feeToSlider = f => Math.round(1000 * Math.log(f / 0.01) / Math.log(500));

function wire() {
  $('pool-search').addEventListener('input', refreshPoolOptions);
  $('dex-filter').addEventListener('change', refreshPoolOptions);
  $('pool-select').addEventListener('change', e => { if (e.target.value !== '') selectPool(+e.target.value); });
  $('capital').addEventListener('input', e => {
    const v = +e.target.value;
    if (isFinite(v) && v >= 1) { state.capital = Math.min(v, 10000000); render(); }
  });
  document.querySelectorAll('.cap-btn').forEach(b => b.addEventListener('click', () => {
    state.capital = +b.dataset.capital; $('capital').value = state.capital; render();
  }));
  document.querySelectorAll('.win-btn').forEach(b => b.addEventListener('click', () => {
    if (!b.disabled) { state.window = b.dataset.window; render(); }
  }));
  $('fee-slider').addEventListener('input', e => { state.feePct = sliderToFee(+e.target.value); render(); });
  document.querySelectorAll('.hair-btn').forEach(b => b.addEventListener('click', () => {
    state.haircut = +b.dataset.haircut; render();
  }));
  $('cost-toggle').addEventListener('change', e => { state.costsOn = e.target.checked; render(); });
  $('compare-select').addEventListener('change', e => { state.comparePair = e.target.value; renderCompare(); });
  let t; window.addEventListener('resize', () => { clearTimeout(t); t = setTimeout(() => renderChart(current()), 120); });
}

/* ---------- load ---------- */
async function init() {
  let data;
  try {
    const res = await fetch('data.json');
    if (!res.ok) throw new Error('HTTP ' + res.status);
    data = await res.json();
  } catch (e) {
    setText('hook-line', 'The snapshot is missing.');
    setText('snapshot-line', 'data.json not found next to this page — no numbers are shown rather than invented ones.');
    setText('hook-sub', 'Rent Due reads one labelled CoinGecko / GeckoTerminal snapshot (data.json). Generate it, then reload.');
    return;
  }
  state.data = data;
  state.pools = (data.pools || []).filter(p => p && p.reserve_usd > 0);
  const when = clean(data.generated_at);
  setText('snapshot-line',
    `Snapshot, not live · ${when.replace('T', ' ').replace(/:\d\dZ$/, ' UTC')}` +
    `${data.calls ? ` · ${data.calls} API calls` : ''} · ${state.pools.length} Solana pools · CoinGecko / GeckoTerminal`);
  setText('footer-line',
    `Rent Due — built for the Superteam Long Tail hackathon. Snapshot ${when} ` +
    `(${state.pools.length} pools${data.calls ? `, ${data.calls} CoinGecko calls` : ''}). ` +
    `The fee field was null for every pool in it, which is rather the point.`);
  const dexes = [...new Set(state.pools.map(p => clean(p.dex)))].sort();
  const df = $('dex-filter');
  const all = document.createElement('option'); all.value = ''; all.textContent = 'All DEXes'; df.append(all);
  for (const d of dexes) {
    const o = document.createElement('option'); o.value = d; o.textContent = dexName(d); df.append(o);
  }
  const opening = pickOpeningCase();
  state.poolIdx = opening.poolIdx; state.window = opening.window;
  $('fee-slider').value = feeToSlider(state.feePct); // scenario stays exactly 0.25% until dragged
  wire(); refreshPoolOptions(); render();
  window.__rentdue = { compute, windowBars, state, current, selectPool, render };
}
init();
