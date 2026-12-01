# R3-03 (RND1-12): independent audit

Auditor run 2026-12-01 02:53-03:00 UTC (`date -u`). Own code in `audit/` (`recompute.py`, `checks.py`, `checks2.py`,
`spot_fetch.py`; outputs `audit/recompute_out.json`, `audit/checks_out.json`, `audit/spot_fetch_out.json`). None of the
executor's functions is imported. The only shared inputs are the executor's raw downloads (gamma event JSON, CLOB price
points, data-API tapes), `ladders.csv` (P per ladder) and `markets.csv` (token per bucket). I checked those inputs on their
own: P against the calendar and gamma, tokens against the event JSON, and a hash-fixed sample against the live APIs.

## Verdict: HOLDS. KILL follows from the protocol and the data.

- The frozen files have not changed since 62b889f. `git diff 62b889f` is empty for all three, and the sha256 values match
  the committed blobs: protocol.md `962c0f45…8e66`, round2/COMMON.md `127c04a6…bbe8`, round1/COMMON.md `1751e693…f38`.
- INCONCLUSIVE conditions come first, and none holds:
  - 94 placed report ladders (at least 40 needed).
  - 51 report clusters (at least 20 needed).
  - Prices-history missing for at most 25 of 207 report ladders (12.1%, at most 25% allowed). This is my strictest
    count; the executor counts 12.
  - Liveness not computable: 0 ladders. Every modal market has a tape.
  - Tune ladders were placed in all 8 variants (41 to 126 each).
- Kill conditions on the selected variant v4 (report period): all four fire.
  - D1 = -0.163 per ladder, which is <= 0.
  - D2 = -2.886 in my bootstrap (-2.959 in the executor's), which is < 0.
  - D3a = -39.94, which is <= 0.
  - D3b = -168.46, which is <= 0.
- The book-audit exception and the out-of-sample ruling apply only when no kill fires, so neither is needed here.

## What I recomputed and what matched

- **Whole engine, own code.** I wrote my own:
  - title parsing and numeric order;
  - print rule: the last point in [T-3 h, T-1800 s];
  - modal choice, with ties going to the lower bucket;
  - band check;
  - liveness: at least one tape trade in [T-6 h, T];
  - legs A and B, with one neighbour taking the whole stake;
  - cost 1 - print + c (leg A) or print + c (leg B), fee 0.01·q·(1-q), shares S/(cost+fee), payout from gamma outcomePrices;
  - the 200 USD capital account;
  - clusters, D1, D2, D3.

  I ran this on all 16 cells (8 variants × tune and report). Placed counts, cluster counts, D1, totals, D3a, D3b, the top-3
  cluster ids and their sums, and the status counts (report v4: 94 placed, 25 with fewer than 3 buckets, 80 out of band,
  8 not live) all match the executor's tables exactly. The 94 placed v4 events are the same set, with net per ladder equal
  to within 5e-5.
- **Selection.** On tune data alone, the argmax of tune D1 is v4 (-1.761). The other seven variants are all lower:
  -2.614, -2.871, -4.174, -4.488, -3.392, -3.785, -5.533. The selection is a deterministic function of tune data, so the
  background download of report prices cannot have influenced it.
- **P and T.** All 83 economics ladders match exactly one row of the frozen calendar (`econ_release_lag/release_calendar.py`)
  by pattern, and P equals that row's time. All 321 counter ladders have P equal to the single gamma `endDate` of their
  markets. In every case T6 = P - 6 h and T24 = P - 24 h. Mismatches: 0.
- **Ladder universe.**
  - `markets.csv` holds every market of every ladder event, and each Yes token equals clobTokenIds[index of "Yes"].
    Mismatches: 0.
  - Every ladder event is negRisk and has at least 3 markets.
  - Only one dropped economics event matches a calendar pattern: `fed-decision-in-september-568`. It is not negRisk, so
    dropping it is correct.
  - The weather control is exactly the first 300 by sha1 of slug in each period.
- **Look-ahead in the prices.** None of the 4,813 economics and counters tokens has a stored point later than P - 6 h. The
  print rule never uses a point after T - 1800 s.
- **Spot check against the live APIs.** Sample: the 4 placed v4 report ladders with the smallest sha1 of slug, fixed before
  any value was looked at (Mexico GDP Q3, Elon Oct 30-Nov 6, White House Nov 10-17, core CPI y/y September). For each I
  fetched CLOB prices-history of the modal Yes token and the gamma outcome. In 4 of 4, the print equals the stored print
  exactly and the outcome equals the stored outcome. Requests: 4 to clob and 4 to gamma, with UA research-probe/1.0 and at
  least 2.5 s between requests to the same host. No archive hour was downloaded.
- **Secondary numbers.** These match results.md:
  - All 8 report variants.
  - Rule variants: no liveness -0.241; c=0 +0.244; c=0.02 -0.534; fee 0.04 -0.364.
  - Control: tune -6.534 (51 ladders), report -2.292 (25 ladders).
  - Out of sample: 53 ladders, D1 -2.146.
  - Hit rate: 182 ladders, 0.764 vs 0.772. Counters 0.863 vs 0.837; economics 0.510 vs 0.607.
  - Cuts by family, tier, month and half. The D1 values and totals match exactly; the D2 values differ only by the
    bootstrap implementation.

## Findings (none changes the verdict)

1. **D2 depends on the bootstrap implementation.** My resampler gives p5 = -2.886 (seed 7, Python `random`); the executor's
   gives -2.959. Across the cells the gap is between 0.05 and 0.2. Every D2 is below 0 in both implementations, for all 8
   report variants and all rule variants.
2. **The "prices-history missing" count depends on the definition.** The executor reports 12/207 (5.8%). With the print
   window at T6, I find 19 ladders with no bucket printed and 25 with fewer than 3 buckets printed (12.1%). The 25% threshold
   is far away under any of these definitions.
3. **Liveness is genuine, not a truncated tape.** For the 8 not-live v4 ladders, each tape starts 182 to 2,140 h before
   T - 6 h and continues more than 6 h after T, with no trade in the window. Dropping liveness changes nothing: D1 -0.241,
   D3a -66.5, D3b -177.7, and all kills still fire.
4. **Concentration.** The total is negative (-15.33) even though a few clusters are strongly positive. The top cluster (one
   day) carries +60.82 and the top 3 carry +153.13. The result is not carried by one positive market; 66 of the 94 ladders
   lose, the worst at -10.00, which is a full stake. Every losing ladder is in the totals.
5. **Requests.** The log records nothing over 2 s/host on clob. It shows 1-second gaps on data-api (39), huggingface (56)
   and gamma (8), and 0-second gaps on huggingface (4). The log is written at completion, while `net.py` spaces request
   starts 2 s apart and runs downloads serially, so these gaps are consistent with the rule; I cannot prove a breach.
   - About 15 early exploratory requests are not logged (the executor says so).
   - The report-period prices were downloaded "in the background", which may have been a second process. That would break
     "one process per agent", but it cannot be verified. The clob log shows no throttle breach.
   - There was no 403, and every host is on the allowed list.
6. **NOTES_IMPL changed after the freeze, without effect.** A post-freeze edit changed the rule for an unsettled outcome:
   such a ladder stays placed and is listed. No case occurred.
7. **Deviation 1 is not a deviation.** The protocol names CLOB prices-history, and the batch endpoint is the same CLOB
   source. The spot check reproduces its prints exactly.
8. **The resting-order checks do not apply.** The protocol is a taker test (no resting order, no queue). Leg A is a
   modelled taker buy at the print + c. The book audit (+0.025 average real ask over the model on 49 ladders) points the
   same way as the KILL.
9. **Not recomputed.** These numbers only matter for a would-be CANDIDATE, and the KILL rules that out:
   - the tape-entry variant (+1.319, D2 -2.05; reported, not deciding);
   - the book-audit numbers;
   - the rebuilt discovery lists (54 economics events against 53 in the README, and 24 Elon events). These lists only
     feed the out-of-sample cut.

## What is safe to say, and what is not

Safe to say:
- With the frozen variant v4 (H 6 h, buy "No" of the modal bucket, band 0.40-0.90, print + 0.01, today's fee), the rule
  lost -0.163 USD per 10 USD ladder on 94 Oct-Nov ladders. The bootstrap 5-95% interval spans zero, and removing economics
  or the top 3 clusters makes the total clearly negative. RND1-12 closes with KILL.
- All eight variants were negative in tune, and seven of eight are negative in report.
- On ladders outside the discovery events, the rule loses -2.15 per ladder (53 ladders).

Not safe to say:
- That economics, tier A, the H24 narrow band (+0.584 in report, -2.871 in tune) or the tape-entry variant has an edge.
  These are post-hoc cells or non-deciding rows.
- That the modal bucket is calibrated in general. The pooled hit rate (0.764 vs 0.772) hides opposite signs in the two
  families: economics below its print, counters above.
- Anything about fills at the touch. The book audit had only 3 live ladders and did not check size.
