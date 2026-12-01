# R4-04 audit (independent auditor)

Audit run 2026-12-01, start 07:55:07 UTC, end about 08:01 UTC by `date -u`. One process, peak memory well under 2.5 GB.
No requests to any host. No executor file and no frozen file was edited. My own code is in `audit/` (a1-a5), and it imports
nothing from the executor's scripts.

## Verdict: **HOLDS**

The protocol's verdict order, applied by me to my own numbers, gives **NEUTRAL**, the same as the executor.

- INCONCLUSIVE conditions, checked first: 1,669 events with a birth (needs at least 20); taker-side check 50 of 50 (needs at
  least 95%; recorded at 05:59 UTC, before the first analysis run at 06:29); +24 h mark missing for 0.0% of first-trade USD
  (limit 30%). None fires.
- EMPTY: D1 = 175,023.2 USD a day, which is at least 50, so not EMPTY.
- SELLERS: D2 = -0.0169 is not at most -0.05, and p95 = +0.0190 is not below zero. Not SELLERS.
- BUYERS: D2 is not at least +0.05, and p5 = -0.0503 is not above zero. Not BUYERS.
- So the verdict is NEUTRAL.

The verdict depends on one classification. The sample excludes esports as sports. That choice was written in NOTES_IMPL.md and
committed in 65893ef at 06:18 UTC, before any deciding number existed. With esports added, the reading would be SELLERS. See F1.

## Frozen files

`git diff 936b901` is empty for protocol.md, round2/COMMON.md and round1/COMMON.md. Their sha256 values equal those of the
copies at 936b901: 3328c51b..., 127c04a6..., 1751e693.... `NOTES_IMPL.frozen.md` is byte-identical to the NOTES_IMPL.md
committed at 06:18 UTC. Section 2 of that file already contains the esports and short-crypto rules.

## What I recomputed and what matched

1. **Births and classes** (`a1_births.py`). I started from the raw gamma records (`gamma_births.jsonl`), the candidate list and
   the first-record times (`hours/*.fs.parquet`). From these I recomputed the window [H0, HEND-30 h), the age rule
   (first record minus createdAt in [-300 s, 3600 s]), short crypto (crypto category with lifetime under 24 h) and L/S (at
   least 3 markets of the event created in the same UTC hour). Result: 7,091 births, L 5,888, S 1,203, in 1,669 events. The
   L/S split agrees with the executor's market table market by market (0 disagreements).
2. **Deciding numbers** (`a2_deciding.py`). I took only price, size, side and the +24 h mark of each print. Age, class and
   event membership come from my own birth table, and the bootstrap is my own code (2,000 resamples over events, seed
   20261201, ratio of sums). Every number matches the executor to the last digit:
   - D1 = 175,023.2246: 670,922.36 USD of buys over 3.833 days, 14,714 buy prints.
   - D2 = -0.016895, p5 -0.050323, p95 +0.019030.
   - D3 = -0.036491, p5 -0.119486, p95 +0.021977, over 42,012.50 USD of sells.
   - Concentration: top event 15.88%, top 3 32.03%, top 10 54.99% of 444 events; largest day 38.04%.
   - Marks: 0 prints at negative age, 0% of first-trade USD without a mark. Mark sources by USD: book 42.27%, settled
     48.66%, last valid 6.62%, last print 2.45%.

   My per-print value (mark - price) x size, or (price - mark) x size for a sell, equals the executor's `val24` exactly.
3. **+24 h book marks** (`a3_marks.py`). For all 10,197 book-marked first trades, I took the last point of the minute
   adjusted-midpoint series at or before print + 24 h, mirrored for prints on the other token. All 10,197 agree with the
   executor (no difference above 0.001). No mark point lies after print + 24 h.
   - 3 prints have their mark point before the print. In each case the book had not changed between the print and +24 h,
     so the mark is still the book state at +24 h. This is not look-ahead.
   - None of the 1,257 last-valid marks uses a midpoint from before the print.
4. **Settled marks** (`a3_marks.py`, `a4_settled.py`). For all 5,600 settled marks (346,944 USD), the gamma closedTime is at
   or before print + 24 h (0 exceptions), so no settlement is used before it happened.
   - The settlement value agrees with the last decisive pre-close midpoint of the stored token on 5,561 of 5,561 prints
     (the remaining 39 had no decisive midpoint).
   - It equals the gamma outcome on 5,600 of 5,600.
5. **Completeness of prints** (`a3_marks.py`, `audit/completeness_sample.csv`). Before looking at any value, I fixed a sample
   of 300 deciding births by `sha256('r404audit' + cid)`. For each birth I compared the 5 full clock hours inside age 0-6 h
   with the trade counts and notional that the earlier exchange sweep recorded independently (`*.mk.parquet`). Result:
   1,500 of 1,500 market-hours match exactly, with 494 prints and 18,608 USD on both sides. No prints are left out in the
   sample.
6. **results.md against the tables.** The values in `out/numbers.json` equal `s5_final.log` (0 keys differ). The verdict
   table and the sensitivity rows in results.md quote the csv values correctly.
7. **Augmented "Other" markets.** 0 deciding births have `negRiskOther`. 133 sit in augmented events, but none of their
   questions is an "Other" market. This agrees with the executor.

## Findings

- **F1. The verdict depends on the esports classification.**
  - With esports births added, D2 is -0.0817 (p95 -0.0228), which would read SELLERS. Without them it is NEUTRAL.
  - The exclusion was written down and committed before any number (06:18 against the first run at 06:29). It also matches
    the venue's own taxonomy, which puts esports under sports. So it is a legitimate pre-registered reading of "sports" in
    the protocol, not a choice made after seeing the numbers.
  - The "with esports" row is not a valid alternative computation either. It counts age from the first record because
    esports has no createdAt.
  - Size of the effect: if the protocol's "sports" were read narrowly, the label would change. This is an ambiguity in the
    protocol, not an error by the executor.
- **F2. The short-crypto lifetime uses closedTime (when the market actually closed), not endDate (when it was scheduled to
  close).** This rule was pre-registered.
  - 25 births were excluded because they closed within 24 h. All 25 are hit-price markets that resolved Yes early. That is
    a selection by outcome, but the earlier exchange sweep shows 0 USD of trades for them at age 0-7 h, so they have no
    effect on D1-D3.
  - The reverse case: 155 daily "what price will X hit on <date>" markets were scheduled for under 24 h (median 23.997 h)
    but closed later. They stay in the sample and carry 303,340 USD of buys (45% of the buy USD), with a D2 of -0.050.
  - Under the endDate rule they would be dropped. Then D2 = +0.0104 (p5 -0.0047, p95 +0.0215), which is still NEUTRAL.
- **F3. Settled marks carry 48.7% of the first-trade USD.** For markets that settle before +24 h, D2 measures the realised
  outcome, not a market price. This is disclosed. The sensitivities without settled marks (D2 +0.0100) and with live
  book marks only (D2 +0.0108) are also NEUTRAL.
- **F4. Concentration.** One event carries 15.9% of D1, the top 3 carry 32.0% and the top 10 carry 55.0%. The largest day
  (23 November) carries 38.0%, and the three largest days carry 83.7%. My recomputation of the day shares matches the
  results.md table. Seven of the ten largest events are bitcoin or ethereum hit-price ladders.
  - Without the three largest events, D2 is +0.0192 and its interval is entirely above zero (+0.0038 / +0.0323), but D2
    stays far from +0.05.
  - The two halves of the window differ: D2 is -0.0372 in the first half and -0.0005 in the second. The overall NEUTRAL
    reading does not depend on any single event or day.
- **F5. Coverage.** Only 122 of 240 sweep hours were processed, so the window covers 3.83 of the 10 days. Sports files were
  not read at all. The protocol sets no minimum number of days, and the sample conditions hold. The result describes 20-23
  November only.
- **F6. Rule breaches (process, not result).**
  - (a) Memory went above the 2.5 GB limit: 4.6-6.9 GB and later 3.8 GB, for about 15 minutes in total. This is
    disclosed.
  - (b) A downloaded archive hour, `data/round4_r04_first_takers/raw/2026-11-25T02/`, is still on disk (274 MB). It was
    never extracted and never deleted. round2/COMMON.md says "every downloaded archive hour is deleted right after
    extraction". This is not disclosed, and the folder should be deleted. Total new files stay under 1.5 GB (about 480 MB).
  - (c) Two processes ran at once during test runs. This is disclosed, and their numbers are not used.
- **F7. Requests.** The gamma log shows 459 requests, not "about 560" as reported. All returned 200, and there was no 429
  or 403. The client is single-threaded with a 2.1 s gap enforced before each request, and the User-Agent is
  `research-probe/1.0`. Both hosts are on the round2/COMMON.md allow list, so skipping the robots.txt check is allowed. I
  found no breach. The "about 560" figure overstates the requests and does not change anything.
- **F8. Liveness.** The yield map's minute-by-minute liveness check was not rebuilt. The substitute (a two-sided adjusted
  book at the mark, a side-consistency check of each print, and a "live book marks only" sensitivity) was written in the
  frozen notes, and with it D2 is still NEUTRAL. This is a weaker liveness control than round1/COMMON.md intends, and it
  is disclosed.

## What I did not recompute

- The replay of the books from the raw archive and the 50-print side check. The raw hours are deleted, and downloading them
  again does not fit the 40-minute budget.
- My check of the marks starts from the executor's minute midpoint series (`hours/*.mid.parquet`), not from raw book rows.
- The side convention stands on the executor's 50/50 check, recorded at 05:59 before any number. At scale, 4.7% of
  first-trade USD contradicts its side against the pre-print book, and dropping those prints gives D2 -0.0159
  (executor's sensitivity row).

## What is safe to say

- Under the frozen protocol and its pre-registered implementation, R4-04 is NEUTRAL. First takers of new non-sports markets
  exist: about 175,000 USD a day of buys at age 0-6 h on 20-23 November. At the +24 h mark they were neither clearly paid
  nor clearly fleeced: D2 = -0.017, with a 5th-95th percentile interval of -0.050 / +0.019.
- D1-D3 are reproduced exactly from independently rebuilt births. The marks and prints are confirmed on all book-marked and
  settled prints and on a 300-market hash sample.

## What is not safe to say

- That resting sellers at birth earn nothing in general. Esports, read as part of the sample, would give SELLERS (F1).
  Sports were not measured at all. Only 3.8 days were covered.
- That the result reflects a market price at +24 h. Half of the USD is marked at settlement (F3).
- Anything about trading capacity. Resting depth near the midpoint at 1 h has a median of 0 USD (Table 5).
- Anything from the descriptive cuts (price bands, categories, halves) as a finding. They are ideas only.
