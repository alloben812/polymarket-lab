# Company numbers as a race (earnings EPS markets) — results

Study run 2026-11-30. Protocol: `protocol.md` (saved before any outcome statistic). Code: `fetch.py`, `analyze.py`
(protocol run), `live_feeds.py` + `live_summary.py` (live feed latency), `attack.py`, `l2fetch.py` + `l2check.py`,
`sens_L.py`, `dir_probe.py` (post-hoc attack and diagnostics, labelled as such). Outputs in `out/`: `report.txt`
(all 15 variants, both parts, fee 0.01 and 0.04), `report_familyB.txt`, `markets.csv`, `attack.txt`,
`l2check.txt`, `sens_L.txt`, `live.txt`. Data in `data/gaps_earnings/` (not in git).

## Verdict: NOTHING TO TEST WITH MONEY (on paper the protocol rule passes at d = 5 s; the attack removes it)

__VERDICT__

## Question

Polymarket lists one binary market per company and quarter: "Will <company> beat quarterly earnings?" = will the
reported GAAP (or non-GAAP) EPS be strictly greater than the consensus strike written in the rules. The number appears
in a press release (wire) and an 8-K (Item 2.02) on EDGAR at a roughly known time. Is there a window of seconds to
minutes after publication in which a simple program on a Mac with a few seconds of reaction could still buy the
winning side at a stale price, after the taker fee? How many such events per month, and how many dollars per month at
order sizes of 20-50 USD (account ~200 EUR) and 200 USD (account ~2,000 USD)?

## Data

- Family A (decision): all 471 closed gamma events with tag `earnings` and `endDate` 2026-08-01 .. 2026-11-29
  (one market each: 354 non-GAAP EPS, 191 GAAP EPS in the whole tag listing; in the window 471 markets, 2 of them
  other titles). 30 have no 8-K with Item 2.02 within [endDate - 3 d, endDate + 45 d] (foreign filers with 6-K, odd
  tickers) and are left out of the timing analysis: 441 markets (early part Aug-Sep 184, late part Oct-Nov 257).
- Whole-market tapes (data-api `trades?condition=`, block time): complete (tape shares = gamma volume in every market
  checked). The markets are thin: median 41 fills and about $1-3K of notional over the market's whole life.
- Publication time: EDGAR `acceptanceDateTime` (UTC to the second; checked against the Atom feed's own stamp and the
  filing files' mtime) of the first 8-K with Item 2.02 (`T_edgar`); the market's first reaction print (`T_react`,
  defined in the protocol) as a stand-in for the wire time, which cannot be fetched at scale from here (BusinessWire
  and GlobeNewswire return 403; PR Newswire RSS has minute stamps and no history). Anchor `T0 = min(T_edgar, T_react)`.
- Fees: current gamma rate per market: 383 markets `economics_fees` 0.01, 88 `zero_fees` 0. Sensitivity at 0.04.
- Post-hoc check data: PendulumFlow V3.1 L2 archive, category `earnings` (HF `chitoyuuri/polymarket-l2-v3-1-archive`,
  CC BY-NC, research use only), 224 hour files around the releases; 337 of the 441 markets fall inside its coverage
  (2026-08-18 .. 2026-11-26).
- Family B (operating numbers: segment revenue, bookings, MAU ladders): 46 events, 227 markets, descriptive only.
- Live latency of public feeds measured from this sandbox on 2026-11-30 11:24-__LIVEEND__ UTC.

## What was run

15 protocol variants on family A: prepared buy of the winner, limit 0.97, active from `T0 + d` (d = 1 s, 5 s, 30 s,
2 min) or from `T_edgar + L + 2 s` ("EDGAR poller", L = median Atom feed latency measured live = __L__ s), times
S = 20 / 50 / 200 USD, each with the fee at the current rate and recomputed at 0.04 (not counted as variants).
Diagnostics (not variants, no decision): the same 15 on family B; EDGAR-poller timing for nine assumed latencies
(`sens_L.txt`); L2 book check of every simulated fill at d = 5 s and EDGAR timing, S = 50 (`l2check.txt`).

__BODY__
