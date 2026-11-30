# Protocol — census of scheduled-number market families

Written 2026-11-30 before any outcome-based statistic. Before writing it I only enumerated gamma events (titles,
rules text, volume, fee type: `enumerate.py`, `templates.py`) and wrote the family classifier `classify.py`. Nothing
below may be changed after the first outcome number; new ideas go to "Ideas, not tested" in results.md.

## Question

Which Polymarket market families are resolved mechanically by a public number published at a known time, how big is
the "stale pool" (winner still buyable below 0.95 after the number is out) in each, how fast do the incumbents take it,
and could a program on a Mac in Serbia (reaction of a few seconds, new account, 0 rebates, about 200 EUR, tickets of
$1-20) take part? The macro releases are covered by `studies/gaps/econ_release_sniper` (audited, WEAKENED); this study
ranks every other family against it and says, for the top five new families, what a paper test would need.

## Data

1. Census universe: gamma events under 61 tags (`enumerate.py`): closed events with end date 2026-08-01..2026-11-30
   (`data/gaps_sched_census/events_closed.json.gz`) and open events now (`events_open.json.gz`). Families by title
   regex (`classify.py`, first match wins). Groups: MACRO (covered by the econ study; its cached tapes
   `data/gaps_econ/` are used), FIX (continuous price fixings / touches: stocks, commodities, FX, crypto; covered by
   `studies/wallets/finance` and `studies/gaps/crypto_levels_vs_options`; census counts only, their published tape
   findings quoted with dates), CONT (continuous counters or rankings with no publication second: app-store rank,
   YouTube views, OpenRouter, AI arenas, earthquakes; census counts only), NEW (tape sample below).
   For MACRO the census counts come from the econ study's market list (`data/gaps_econ/markets.json`), because my tag
   walk misses part of it.
2. Per family: source and schedule (from the rules text, read by me), outcome mapping (bucket ladder / above-below /
   exact rank), resolved events and markets per month and gamma volume per month, taker fee rate (gamma
   `feeSchedule.rate` on the sampled markets, today's rates applied to all dates).
3. Tape sample (NEW families only). Eligible: NEW families with >= 4 resolved events and >= $100K summed gamma event
   volume in the closed set. Per eligible family, events with event volume >= $1,000, split at 2026-10-15 00:00 UTC by
   event end date: up to 6 early and 6 late events drawn at random (Python `random.Random(20261130)`, events sorted by
   slug before drawing); earnings_beat gets up to 12 + 12 because it has ~470 events. Per event the up to 8 markets
   with the highest `volumeNum` (>= $100). Tapes: data-api `trades?condition=`, newest first, stopped 1,000 rows after
   crossing the search start (below), hard cap 20,000 rows per market (status recorded). Winner from gamma
   `outcomePrices` of the resolved market (1/0); markets resolved 50-50 or unresolved are dropped and counted.
4. Readability probe: for every eligible family plus the macro sources already measured, up to 3 scripted GETs of the
   resolution URL named in the rules (status, server, cache headers, whether the page is a bot wall or needs
   JavaScript). Gentle: at most ~40 requests in total.

If downloads do not fit the time budget, the late events are fetched first, then early; families are processed in order
of summed volume (largest first) and whatever is not fetched is listed under Limitations.

## Anchor time A per event

- Exact-time families (publication time stated in the rules or by the publisher's fixed schedule): A = that second.
  These are: netflix_top10 (rules: Tuesday 3:00 PM ET), eggs_cpi_avg_price (BLS CPI release, 8:30 ET, second taken
  from the econ study's calendar for that month), eia_crude (Wed 10:30 ET), mortgage_pmms (Thu 12:00 ET), and any
  other event whose rules contain an explicit "<date>, <h>:<mm> AM/PM ET" publication time.
- All other families: A = D, the first "decisive block" found on the tape: the earliest block time t (block = tape
  timestamp) such that for some market of the event (a) the winner-side price of a print in block t is >= 0.90,
  (b) the median winner-side price of that market's prints in [t - 1800 s, t) is <= 0.75 (at least 1 print; if none,
  the last print before t), and (c) every print of that market in [t + 60, t + 600] has winner-side price >= 0.85
  (if there are any). Winner-side price = p for a print of the winning token, 1 - p for a print of the losing token.
  For exact-time families D is also searched in [T - 60 s, T + 3600 s] and D - T is reported. An event with no D has
  a stale pool of 0 (kept in all averages).
  D uses the outcome only to locate when the information arrived; it is never a trading signal. For D families every
  "trader" number below assumes the trader knows the number at D, i.e. as early as the first informed taker. That is
  an optimistic assumption and is said so with every such number.

## Measures (all per event, then per family)

- Stale print: a taker print that bought the winner (BUY of the winning token or SELL of the losing token) at
  winner-side price wp < 0.95. Profit after fee = shares x (1 - wp) - rate x wp x (1 - wp) x shares.
- Match time = block time - 3 s (lab rule). For exact-time families post-T prints are blocks >= T and window w holds
  prints with match time <= T + w; for D families window w holds prints with block time in [D, D + w].
- Stale pool: profit after fee in windows w = 1, 5, 30, 120 s; stale dollars traded; distinct taker wallets in the
  120 s window and the top-3 wallet share of its profit; info leak = winner-buyable dollars below 0.95 in the 60 s before A.
- Slowness of incumbents: (i) exact-time families: lag of the first stale print after T (block - T); (ii) all
  families: share of the 120-s stale profit printed with match time later than A + 5 s ("slow share"); (iii) median
  match-time offset of the 120-s stale profit dollars.
- Per month: family mean per sampled event x (family events with event volume >= $1,000 that ended 2026-08-01..
  2026-11-29) / (121 days / 30.44). Events under $1,000 count as zero. 95% CI by bootstrap over sampled events
  (2,000 draws).

## Strategy cells (the only two variants)

One prepared buy of the winning outcome per market, limit 0.95, cost cap $20 per market, filled against stale prints
whose match time lies in [A' + r, A' + r + 5 s], cheapest first, getting 1/(k + 1) of each print's shares, k = distinct
real taker wallets on that market's stale prints in the same window (S scenario of the econ study). A' = T for
exact-time families and D - 3 s (match time of the decisive block) for D families. Fee at the market's rate.
- Cell P (primary, the owner's set-up): r = 3 s.
- Cell F (reference, a fast server): r = 1 s.
Both cells are also run, unchanged, on the econ study's mechanical markets (`data/gaps_econ`, A' = T) so the macro
family is ranked with the same yardstick. Net per month and per filled order, early and late part separately,
bootstrap CI by event (by release second for macro). No other variant will be run; any sensitivity is labelled a
diagnostic and counted.

## Time split, unit, clustering

Early part: events with A before 2026-10-15 00:00 UTC; late part (reported separately): from then to 2026-11-29.
Unit: the event (for macro: the release second). All CIs are clustered by it.

## Ranking

Families ranked (1) by stale pool per month in the 120-s window and (2) by slow share. The top five NEW families by (1)
get a paper-test outline (detector, source, mapping table, order type, what to log).

## Decision rule (fixed)

- LIVE MICRO-TEST candidate: a NEW family whose cell P is > $15 a month in the late part with a bootstrap 95% lower
  bound > 0, positive in the early part, an exact-time anchor (or a publisher schedule known to the minute), and a
  resolution source that the probe reads with a scripted GET (HTTP 200, number in the HTML or a JSON API, no bot wall).
- PAPER TEST: cell P point estimate positive in both parts and > $5 a month in the late part, but the CI, the anchor
  or the probe fails; or the family is D-anchored (the trader's detection time is then unknown by construction).
- Otherwise: nothing to test in that family.
- The study ends with the live micro-test of the single best candidate, or, if none, the sentence that nothing here
  deserves one plus the best paper test.

## Rules kept

Public data only, no orders, no wallets, no keys. No third-party bot code. Request rate modest, everything cached under
`data/gaps_sched_census/`. Files in `out/` under 1 MB.
