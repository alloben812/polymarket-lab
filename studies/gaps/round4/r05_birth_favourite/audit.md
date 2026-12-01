# R4-05 audit (independent auditor)

Audit run 2026-12-01, 10:02:41 to about 10:12 UTC by `date -u`. Own code in `audit/` (`a1_recompute.py`, `a2_checks.py`); it imports
nothing from the executor's scripts. Inputs: the executor's extracted prints (`hours_final/*.tr.parquet`), book snapshots
(`*.snap.parquet`), archive resolutions (`*.res.parquet`), first-seen times (`*.fs.parquet`), the gamma copies (`gamma_*.jsonl`) and,
from `markets.parquet`, only the archive category and archive class of each market (the name of its hour file). One process; peak
resident memory of the audit 1,589 MiB. No requests made. No executor file and no frozen file edited.

## Verdict: HOLDS

The reported verdict, **KILL**, follows from the protocol and the data. I recomputed every deciding number and every verdict condition
from the extracted prints and book states with my own code, on the full sample (no sampling needed), and they match the executor's to
the last printed digit, the bootstrap percentiles included.

Verdict order applied by me (INCONCLUSIVE first):

| Order | Condition | My value | Fires |
|---|---|---|---|
| INCONCLUSIVE | under 100 entries | 375 | no |
| INCONCLUSIVE | under 30 events | 227 | no |
| INCONCLUSIVE | decision exit from displayed bids for under 60% of entry USD | 99.12% (3 entries, 60.00 USD settled before the exit moment; 0 remainders) | no |
| KILL | RET zero or negative | -0.1106 | **yes** |
| KILL | bootstrap 5th percentile zero or negative | -0.1280 (95th -0.0940) | **yes** |
| KILL | one event over 30% of positive results | 6.22% (event 1463392) | no |
| KILL | one creation day over 70% | 30.11% (2026-11-26) | no |

KILL follows. The margin is large: no finding below moves RET by more than about 0.004, and the whole bootstrap interval lies below zero.

## What I recomputed, and what matched

| Number | Executor | Audit |
|---|---|---|
| Frozen files (git diff against 38ac68b, sha256) | unchanged | unchanged: diff empty; protocol.md 5ad6631f..., round2/COMMON.md 127c04a6..., round1/COMMON.md 1751e693... identical to the commit |
| Births in the deciding sample (L / S) | 6,600 (6,198 / 402) | 6,600 (6,198 / 402); my birth rule, my L/S grouping from gamma event id and creation hour: 0 mismatches with the executor's market table |
| Rule F triggers (deciding / all births) | 549 / 994 | 549 / 994, found from the prints by my own scan (first taker buy print at 0.70-0.90 inclusive, age 0 to under 6 h, either token) |
| No entry (no ask at or under 0.90 at +60 s) | 174 | 174 |
| N entries / events / creation days | 375 / 227 / 4 | 375 / 227 / 4 |
| Entry notional / cost incl. fees | 6,849.67 / 6,869.46 | 6,849.67 / 6,869.46 |
| Entry fees / sale fees | 19.79 / 23.35 | 19.79 / 23.35 |
| RET decision exit | -0.1106 | -0.11065 |
| Bootstrap 5th / 95th (events, 2,000, seed 20261201) | -0.1280 / -0.0940 | -0.12796 / -0.09403 |
| RET adjusted midpoint +24 h, coverage | -0.0681, 100% | -0.06807, 100% |
| RET to the outcome, coverage, entries without outcome | -0.0560, 64.6%, 135 | -0.05598, 64.56%, 135 |
| Top event / top 3 / top 10 share of positive results | 6.22% / 17.29% / 38.42% | 6.22% / 17.29% / 38.42% |
| Top creation day / top 3 days | 30.11% (11-26) / 78.8% | 30.11% (11-26) / 78.83% |
| Share of entry USD exited through bids | 99.12% | 99.124% |
| Chronological halves | -0.1008 / -0.1202 | -0.1008 / -0.1202 |
| RET without fees | -0.1047 | -0.1047 |
| Table 1 (22 split rows: class, category, day, price band, age band) | as in results.md | every row's N and RET at the decision exit identical |
| Per-entry cost and net proceeds against `out/entries_F.csv` | | 375 of 375 joined, largest difference 5e-6 USD (csv rounding) |
| Strict trigger reading subset (trigger is also the first taker buy of its token) | -0.107, 307 entries | -0.1075, 307; 111 of 549 triggers are not the first buy of their token (79.8% are) |
| Side-consistent triggers only | -0.1143 (351, drops only contradicting) | -0.1151 (348, keeps only confirmed consistent); 92.3% consistent |
| Without the 3 largest events by entry USD | -0.113 | -0.1133 |

Not recomputed: table 2 (replication of R4-04), table 3 (rules G and H), table 4 (excluded classes), the 5 s / 300 s / 5 USD / 100 USD
sensitivities. None of them decides anything.

## Checks asked for

- **No birth that R4-04 read.** Earliest creation in the deciding sample 2026-11-25 02:33:14 UTC, latest 2026-11-28 17:17:00. None of the
  375 markets is a birth in R4-04's market table (all 375 are rows there, as candidates of 20-29 Nov, but with birth false).
- **Entry book is the one displayed at +60 s.** For all 375 entries the entry snapshot is due exactly at my own trigger time + 60,000 ms,
  its last book update and the market's last print are at or before the due time, one snapshot per market. The snapshot code takes the
  book after every event with receive time at or before the due time and before the first later event (I read the added block in
  `s2_extract.py` against R4-04's file: the rest of R4-04's extraction is unchanged apart from the disclosed esports batching and the
  candidate restriction). I did not replay a raw hour myself (that would need downloads); the executor's own raw replay matched 87/87.
- **No fill above 0.90.** Highest ask level used 0.9000 (mirrored prices rounded to 4 decimals); highest average entry price 0.9000.
- **One entry per market, its first trigger.** Unique markets 375 of 375; trigger = first in-band taker buy print in time.
- **Decision exit.** Walk into the token's displayed bids of the snapshot due exactly at entry + 24 h (all 372 bid exits; none of them
  taken from the end-of-record state; no exit book updated after its due time). Remainders: 0. The 3 entries whose market had settled
  before the exit moment are valued at the settlement (all three won, 60 USD), and they count as not-bids in the 60% condition.
- **Fees.** Taker fee = rate x p x (1 - p) per share, per level, on the buy and on the sale, rates from `data/pm_docs/trading_fees.md`
  (weather, crypto, economy, culture 0.01; finance, tech, elections 0.05; geopolitics 0); 0.05 for politics, ai, earnings, world (not
  settled by the file). Rates in the deciding sample: 0.01 for 282 entries, 0.05 for 69, 0 for 24.
- **Exclusions.** No esports and no sports archive category in the deciding sample; the shortest scheduled life there is 49.6 h; no entry
  with an unknown end date; no sports-like slug among the 375 (scan of slugs found only film gross and AI ranking markets).
- **Bootstrap clusters.** Resamples events (gamma event id, market as its own event when missing); my independent implementation with
  the same seed reproduces the executor's percentiles.
- **One event, family or day.** Event 6.22%, day 30.11%. Family: the executor's normalisation gives 141 families, largest
  what-price-will-bitcoin-hit 10.9%; mine gives 142, largest 6.2%. Every creation day is negative on its own (-0.118, -0.077, -0.153,
  -0.089).
- **Taker side convention.** The `buy` flag of the prints comes from R4-04's extraction code, unchanged (R4-04 checked it 50 of 50).
- **results.md against the tables.** Deciding numbers, verdict table and table 1 match `out/` and my recomputation.

## Findings, each with its size

1. **Trigger reading (choice, disclosed, does not change the verdict).** The executor reads "the first taker buy of a token ... at
   0.70-0.90" as the first in-band buy print. Under the stricter reading (the token's first buy must itself be in the band), 307 of the
   375 entries remain and give RET -0.1075. Markets where the stricter reading would trigger later on the other token (no snapshot exists
   for that moment) are not simulated; at most 111 of 549 deciding triggers are affected. With RET near -0.11 on both readings, the
   verdict is KILL under either.
2. **Settled-before-exit entries (protocol silent, small).** 3 entries (60 USD, 0.9% of entry USD) are valued at settlement rather than
   at bids. All three won; dropping them gives -0.114. This does not affect any condition.
3. **Memory (process, not proven for 19 minutes).** Limit 2.5 GB. The 0.5 s sampler (from 08:31) recorded a peak of 2,383,348 KiB
   (2.44 GB decimal, 2.27 GiB) on an esports hour. From 08:11 to 08:31 only 30 s samples exist; they swing quickly (2,264,864 KiB at
   08:28:39, 510,296 KiB 30 s earlier), so a higher peak between samples cannot be ruled out. The in-code abort at 2,300 MiB is checked
   only after each file, so it did not fire when resident memory reached 2,327 MiB inside a file. NOTES_IMPL.md section 2 calls it an
   abort above 2.3 GB, which overstates what it does. The process did not fail, and the second run (1,883 MiB) and the repair pass
   (1,350 MiB) stayed well inside the limit. This has no effect on the numbers.
4. **Hugging Face requests not logged (process).** The number and rate of archive requests cannot be checked from a log. The executor's
   lower bound of about 2,785 is derived, not logged. Gamma: 35 requests, all HTTP 200, no 429 or 403. One logged gap of 1 s
   (08:10:47 to 08:10:48); the code waits 2.1 s between request starts and logs after the response, so this is not evidence of a
   breach. Robots.txt was not read, which is permitted for these two hosts ("allowed without a further check", round2/COMMON.md).
5. **Files.** `raw/` is empty (0 archive files left). New files under `data/round4_r05_birth_favourite/`: 212 MB (limit 1.5 GB), of
   which `hours/` (main pass, 101 MB) and `hours_fix/` (15 MB) are superseded intermediates kept next to `hours_final/`.
6. **Archive hole 29T19 and repair (checked, harmless).** Only 3 deciding entries have an exit moment after 2026-11-29 19:00. Their markets
   were listed from 2026-11-28T16, inside the repair pass's market set (nm_hour from 28T12), so their books come from the gap-free pass.
7. **Clock note (documentation only).** NOTES_IMPL.md addendum 6 is stamped "10:05 UTC", but the file was last written at 10:00:50 and the
   run ended at 10:01:37. The stamp is wrong. Addendum 6 changes paths only.

## What is safe to say

- Rule F, exactly as frozen (follow the first taker buy at 0.70-0.90 in a new non-sports market with a scheduled life of at least 25 h,
  20 USD at the displayed asks 60 s later, capped at 0.90, sold into the displayed bids 24 h later, fees on both sides), lost 11.1% per
  USD on 375 entries in 227 events created 25-28 Nov 2026. Its event-bootstrap 90% interval is -12.8% to -9.4%. KILL; registry B15
  closed.
- The loss shows on every creation day, in both price bands, at both ages, in both classes and in every category with more than a
  handful of entries, and it does not depend on fees, on the side check, on the trigger reading or on the three largest events.

## What is not safe to say

- Anything about the outcome column as a property of the rule. Only 64.6% of cost has a 0/1 outcome, and it is mostly weather.
- That R4-04's descriptive pattern is or is not real. I did not recompute table 2, and it decides nothing.
- That the extraction stayed under 2.5 GB throughout. It did whenever it was sampled finely; 08:11-08:31 was sampled only every 30 s.
- Exact Hugging Face request counts or rates (not logged).
- Anything about sports (not read) or short crypto slug markets (not replayed).
