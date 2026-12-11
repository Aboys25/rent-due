# Rent Due — video script (≤2:30, motion, not a slideshow)

Target **146s (2:26)**, hard max 150s. Snapshot `2026-12-11T10:28:38Z`; every number in `scenes.json` was generated from `docs/data.json` through `rentdue.py`, not hand-typed — render from that file and do not retype figures.

Format: 16:9 1920×1080, Remotion motion graphics (kinetic type, bars drawing, counters, stamps, dial/slider moves) with real UI captures where named. No scene still for more than 4 seconds; no screenshot held as a slide. Energetic, clear narration, short sentences; backsound under the voice, SFX on stamps/toggles; captions per phrase, readable in the safe area. Labels that must survive the render: snapshot timestamp, "reported" on volume, "heuristic" on flags, scenario (not promise) on any fee, not financial advice.

Honesty rails: no APR is ever shown as ours; SCHRO's ~$159,386 is "observed ~10:10Z during the build" (the snapshot itself holds $0.0058); HumidiFi's $865.43 is presented as the warning, never as earnings; Orca "covered" is a scenario result on a past window.

## 1. The pool tripled. The rent was not paid. — 0:00–0:16 (16s, `hook`)

**Narration:** This Solana pool tripled in a day. Poppy, priced in SOL, up two hundred and fourteen percent, over a million dollars reported. An APR page would put it in lights. Its LP still lost to doing nothing.

**On screen:** `Poppy / SOL · PumpSwap` · `+213.99% in 24h` · `$1,067,440 reported volume` · `$54,098 reserve` · `RENT DUE`

**Motion:** Kinetic price line from real 15m bars drawing left-to-right, +213.99% counting up with spring easing; volume bars rise under it; hard cut to a paper rent bill slamming in, stamp RENT DUE. No static frame >2s.

**Visual source:** assets/hero.png · data: `scenes.json → hook.data`

## 2. Why there is no APR here — 0:16–0:32 (16s, `the-null`)

**Narration:** We looked for pool fees first. Thirty Solana pools, eight DEXes, CoinGecko onchain data. The fee field: null. Thirty out of thirty. Any APR on that is a guess times un-audited volume. So we inverted the question.

**On screen:** `30 Solana pools · 8 DEXes · 157 CoinGecko calls` · `pool_fee_percentage: null — 30/30` · `No guessed APR. Ever.`

**Motion:** Grid of 30 pool rows cascading in, fee column flipping to null row by row, counter 0/30 -> 30/30; an APR number starts to render then is crossed out and replaced by a bill.

**Visual source:** Remotion-native (rows/counters from scenes.json) · data: `scenes.json → the-null.data`

## 3. The statement of rent — 0:32–0:54 (22s, `the-bill`)

**Narration:** One thousand dollars into Poppy, full range. Just holding: two thousand and seventy. The LP position before fees: one thousand seven hundred and seventy-two. The gap is the rent due: two hundred and ninety-eight dollars. Paying it needed a one point five four percent fee, believing every reported dollar. At a quarter percent? Forty-eight dollars back. Still two hundred and fifty behind.

**On screen:** `Deposit $1,000` · `Just held $2,069.94` · `LP before fees $1,771.97` · `RENT DUE $297.97` · `Break-even fee 1.5380%` · `At 0.25%: fees $48.43 · net −$249.53`

**Motion:** Bill rows type/print in one by one synced to narration, two outcome bars racing (HODL vs LP), gap between them highlights and becomes the rent line; break-even fee meter sweeps to 1.5380% while 0.25% marker sits far left.

**Visual source:** assets/hero.png · data: `scenes.json → the-bill.data`

## 4. How much do you have to believe? — 0:54–1:16 (22s, `stress`)

**Narration:** Now stress it. The fee is your scenario, never our guess. Volume gets a haircut: some may be wash, routed elsewhere, or not yours. Believe half, the break-even doubles. A tenth, and it is fifteen point four percent. A lease that only works at full belief is telling you something.

**On screen:** `Believe 100% → 1.5380%` · `50% → 3.0760%` · `25% → 6.1520%` · `10% → 15.3801%` · `+ one-sided costs → rent $335.14`

**Motion:** Live UI capture or faithful Remotion rebuild: haircut dial steps 100/50/25/10, break-even number rolls up each step, fee slider drags, one-sided toggle flips and bill total re-stamps. Cursor visible, deliberate moves.

**Visual source:** assets/stress.png · data: `scenes.json → stress.data`

## 5. Boring can be cheap — 1:16–1:34 (18s, `orca`)

**Narration:** Not an anti-LP sermon, though. SOL USDC on Orca, seven days, SOL down fourteen percent. Ten thousand dollars owes twenty-eight dollars of rent. Break-even: five thousandths of a percent. Some leases are cheap. Now you can tell which.

**On screen:** `SOL / USDC · Orca · 7d` · `SOL −14.34% · $734,336,228 reported` · `Rent on $10,000: $27.73` · `Break-even 0.00535%` · `7.41×/day · no flag`

**Motion:** Tone shift: calm deep pool, slow bars, small rent line next to a tall fees bar; haircut dial cranks down and the bill stays green/paid. Stamp: RENT COVERED (scenario, not a promise).

**Visual source:** assets/evidence.png · data: `scenes.json → orca.data`

## 6. Same pair, different landlords — 1:34–1:50 (16s, `flag`)

**Narration:** Same pair, six DEXes. HumidiFi reports thirty-three point six million through a ninety-six thousand dollar reserve. Three hundred and fifty times a day. Red flag. Believe it all, and the model prints eight hundred and sixty-five dollars of fees on a thousand. That number is the warning.

**On screen:** `SOL/USDC on 6 DEXes` · `HumidiFi: $33,592,752 through $96,041` · `349.8×/day — RED FLAG (heuristic)` · `Believe it all at 0.25%? $865.43 fees on $1,000`

**Motion:** Comparison table builds row by row sorted by reserve, turnover bars grow; HumidiFi bar bursts past scale, red flag stamp, haircut dial appears beside it. Heuristic label stays on screen.

**Visual source:** assets/compare.png · data: `scenes.json → flag.data`

## 7. The exhibit we did not plan — 1:50–2:06 (16s, `drained`)

**Narration:** This one drained while we built. SCHRO SOL: about a hundred and fifty-nine thousand in reserve at ten ten UTC. Eighteen minutes later, zero point zero zero five eight dollars. We kept it in. The engine refuses to invent a break-even for an empty pool.

**On screen:** `SCHRO / SOL · created 07:20:10Z` · `~10:10Z  $159,386` · `10:28:38Z  $0.0058` · `REFUSED: reserve under $1`

**Motion:** Reserve gauge draining in real time against a UTC clock 10:10 -> 10:28, bars still printing volume; bill form tries to fill, then a REFUSED stamp. Quiet beat, no music swell.

**Visual source:** assets/drained.png · data: `scenes.json → drained.data`

## 8. The fine print, on the page — 2:06–2:18 (12s, `fine-print`)

**Narration:** One model, labelled everywhere: full range, endpoint loss, today's reserve. Concentrated ranges, protocol cuts, rewards, gas, MEV: outside it, and the page says so. History, not a forecast. Not advice.

**On screen:** `Full-range CPMM · endpoint IL · now-reserve` · `Not modelled: CLMM/DLMM ranges · protocol cuts · rewards · gas/MEV` · `Snapshot 2026-12-11T10:28:38Z · not financial advice`

**Motion:** Fine-print panel scrolls/pans with key limits highlighting in sync; model formula assembles term by term. Keep text readable, hold last line.

**Visual source:** assets/evidence.png · data: `scenes.json → fine-print.data`

## 9. Read the lease first — 2:18–2:26 (8s, `close`)

**Narration:** Rent Due. No wallet, no key, every number reproducible. Read the lease before you sign it.

**On screen:** `RENT DUE — the LP break-even stress test` · `Static app · audit CLI · 26 tests · keyless refresh` · `Data: CoinGecko / GeckoTerminal` · `[PARENT: demo + repo URL]`

**Motion:** Bill folds into logo/wordmark, CLI command types in under it, URLs fade in. End on held frame with URLs readable >=2s.

**Visual source:** assets/phone.png · data: `scenes.json → close.data`

## Render checklist (parent)

- [ ] Fill `[PARENT: demo + repo URL]` in the close; hold URLs readable ≥2s.
- [ ] Voice + backsound + SFX present; loudness checked; captions per phrase.
- [ ] Verify final file: streams, duration ≤2:30, a frame per scene, motion proof (no still scene >4s), numbers on screen = scenes.json.
- [ ] Thumbnail: the Poppy bill with RENT DUE $297.97 and +213.99% — real numbers only.
