# R3-01 audit (independent auditor)

Audited 2026-12-01 02:16-02:27 UTC (`date -u`). Own code in `audit/` (no executor function imported; the executor's
per-hour records in `data/r01_btc5m_late_bid/dec/` were read as data only, never its scripts).

## Verdict on the report: HOLDS

The reported verdict **INCONCLUSIVE** follows from the protocol and the data. Applying the protocol order myself
(INCONCLUSIVE conditions first):

| INCONCLUSIVE condition | executor | auditor | holds? |
|---|---|---|---|
| fewer than 30 processed hours | 39 | 39 tags processed of 40; 2026-11-30T20 has no Binance closes on disk (`btc1s_1130.npz` ends 2026-11-30 19:09:59), all 36 of its leader inputs are NaN in my code | no |
| fewer than 300 windows passing checks (1)-(4) at T = (b) | 219 | 219 from the records; **upper bound from my own leader code alone: 244 of 468** (256 even if the skipped hour counted fully) | **yes, whatever checks (1)-(3) do** |
| replay match below 97% | 1294/1295 = 99.92% | 1294/1295 summed from the records; own replay of the sample hour 36/36 | no |
| `side` check below 95% | 74.87% (294,485/393,303); first hour 80.25% | counters re-summed: same; own replay of the sample hour 83.80% (executor 83.79% on the same hour); first hour 8,777/10,937 = 80.25% | **yes, on either reading of "first hour" or "all hours"** |
| fewer than 30 placed orders in every 0.990 cell | 200/200/200/200/198/198 | same | no |

Two conditions hold; either alone gives INCONCLUSIVE. The window condition does not even depend on the book: fewer
than 300 windows have a defined leader at T = (b) at all.

## What I recomputed and what matched

- **Frozen files.** `git diff 62b889f` is empty for `protocol.md`, `round2/COMMON.md`, `round1/COMMON.md`; sha256 of
  the working copy equals sha256 of the file at 62b889f for all three (`ceec7edd...`, `127c04a6...`, `1751e693...`).
- **Sample.** My own sha1 ordering of the 2,520 tags gives ranks 434-473 = 2026-10-16T18 ... 2026-09-07T16, the same 40
  tags; the 39 records in `dec/` are those tags minus 2026-11-30T20.
- **Leader (all 468 windows x 3 T)** — `audit/a1_leader.py`, own implementation of the protocol formula (K = mean of
  closes (t0-60, t0]; s* = floor(T - 1.15); E and sd by the fair.py lock-in formula, sigma 900 s x 1.3; G >= 5 bp and
  z >= 3). Leaders defined: (a) 232, (b) 244, (c) 242. Against the executor's per-window G and z
  (`audit/a2_compare_leader.py`): identical leader in 1,365 of 1,365 (window, T) pairs that have G and z (the other 39
  are the T = t1 + 2 s of each hour's last window, beyond the hour); max |dG| = 1.5e-7 bp. Only Binance closes up to s*
  enter (no look-ahead, no outcome, no priceToBeat).
- **One full hour replayed by my own code** (`audit/a3_hour.py`), hour fixed before looking at any value by
  sha256("R3-01 audit sample") mod 39 over the sorted processed tags = **2026-11-09T16**. (By chance it is one of the
  four hours the executor re-downloaded for its own fill audit.) Results against the executor's record of that hour:
  - status at each T (checks 1-4, incl. liveness as written: stored-token `book`/`price_change` row in [T-10 s, T] and
    stored-token `last_trade_price` in [T-60 s, T]; `market_resolved` by T): identical in 35 of 36 (window, T); the one
    difference is the last window's T = t1 + 2 s, which the executor marks `0_beyond_hour` (T lies after the file ends),
    a defensible exclusion that does not touch (b);
  - tick proof by rows received by T: same placed/not placed in all 92 order slots of the hour;
  - Q at T (displayed size at our price on our side; Down bids as Up asks at 1 - p): 56 placed 200 USD orders, max
    |dQ| = 3e-11 shares;
  - fills (stored-token trades received strictly after T, taker on our side, at-price trades first reduce Q, through
    trades set Q = 0, cancel at `market_resolved` receive time or t1 + 120 s): the only fill of the hour (t1-30s, 0.999,
    Up, Q = 0, 200.2 of 200.2 shares, first fill +0.801 s) identical; no other order filled in either computation;
  - leader's displayed ask side empty at T in 24 of 24 passing (window, T), so no bid could cross;
  - side check of the hour 9,270/11,062 = 83.80% (executor 9,269/11,062). Timing sensitivity (`audit/a4_side_variant.py`,
    information only): book from rows received before the trade 84.1%, from rows with venue timestamp before the
    trade's 83.7%. The failure of the 95% check is not an artefact of the replay clock.
- **Cells** (`audit/a5_cells.py`, from the per-order records, own placement filter, own outcome join via gamma
  `op` = outcomePrices, own kill test): placed, filled markets, losing markets, totals and D1 of all 24 cells equal
  results.md (e.g. t1-30s 0.990 200 USD: 200 / 1 / 0 / +2.0202 USD / D1 1.2432; t1-30s 0.999 200 USD: 65 / 4 / 0 /
  +0.5188 / 0.3193). 23 of 24 cells killed (information only). Bootstrap p5/p95 of the 0.990 cells equal
  (0.0/3.7296, 0.0/0.9323).
- **Queue table**: medians and p90 of Q for all 12 (T, price) rows equal results.md (34,160 / 37,975 / 116,720 at
  0.990; 3,789 / 3,397 / 3,334 at 0.991).
- **Requests**: `status.jsonl` shows one final host (`us.aws.cdn.hf.co`) for all 39 hours, no 429/403 in the driver
  logs; `fetch_hour.sh` sends `research-probe/1.0`, sleeps 2 s after every request, one file at a time. 2026-11-30T20
  was never downloaded. Distinct archive hours: 39 (the 4 audit re-downloads are the same hours), within the 40-hour cap.

## Findings, with size

1. **None changes the verdict.** The window condition (244 at most < 300) and the side condition (74.87%, 80.25% on
   the first hour, 83.8% on my sample hour) each hold independently of the executor's book code.
2. **Bootstrap p5/p95 of the 0.999 cells differ from mine** (executor 0.0018/0.1866 and 0.0018/0.688; mine
   0.0308/0.1857 and 0.0686/0.6429, same seed 7, different generator). With 3 of 4 fills carrying almost all of the
   result in 468 windows, P(no draw of those 3) is about e^-3 = 5%, so p5 sits on a knife edge and depends on the RNG.
   Information only; it does not enter any condition.
3. **Peak memory under-reported by about 85 MB.** results/NOTES say the highest RSS was 2,331 MB (3-s sampler); the
   per-hour records carry `maxrss_mb_children` = 2,416 MB from 2026-11-11T16 on. That is below 2.5 GiB but slightly
   above 2.5 GB in decimal units; a reporting gap, not a decision issue.
4. **`hour_edge`** (executor decision frozen in NOTES_IMPL before any number) removes the last window of each hour from
   every cell (18-19 orders per (a)/(b) 0.990 cell). Not in the protocol text; it lowers D1 by about 1/12 and does not
   touch any INCONCLUSIVE count (219 counts those windows). Disclosed.
5. **The only 0.990 fill** comes from four BUY prints at 0.08-0.11 while the replayed Up ask book showed ~11,900 shares
   at 0.010 — prints the displayed book cannot produce. The rule (through-prints fill their whole size) is applied as
   written; the executor discloses it. It matters only for the information-only cell that escaped the kill test.
6. **Auditor's own limit breach.** The first run of `audit/a3_hour.py` peaked at 4,262 MB RSS (pyarrow decimals
   converted to Python objects), above the 2.5 GB limit of this audit; it ran once, ~40 s, single process. The later
   run (`a4_side_variant.py`, floats) peaked at 1,584 MB. Requests of this audit: one archive hour (2026-11-09T16:
   listing + `crypto.parquet` + `opening_state.parquet`, 194 MB) from huggingface.co / us.aws.cdn.hf.co with
   `research-probe/1.0` and 2 s between requests; deleted right after use.

Not checked: liveness and Q on the other 38 hours (the sample hour had no not-live window, so the executor's 27
not-live windows at (b) are unverified by own code; the verdict does not depend on them); the capital rule (never
binding: 0 orders refused for capital in the report); the executor's variants (information only).

## What is safe to say

- R3-01 is **INCONCLUSIVE** on two named pieces: too few windows with a defined leader at t1 - 10 s (219 pass checks
  1-4; at most 244 have a leader at all, against 300), and a `side` meaning the replayed book supports at only 75-84%
  exactness. More hours fix the first; the second needs a rule decision, not data.
- On this sample a newcomer's resting bid at 0.990 essentially never fills: one fill in 598 placed 0.990 orders, and
  that one only through prints that the displayed book contradicts. Median queue ahead at 0.990 is 34-117 thousand
  shares; at 0.991 about 3.3-3.8 thousand, yet no 0.991/0.995 order filled.
- The leader's displayed ask side was empty at T in every placed order (635 by the report, 24 of 24 in my hour).

## What is not safe to say

- Not KILL: the kill test (23 of 24 cells) is information only, because an INCONCLUSIVE condition holds. R08 and
  RND1-14 are not closed by this run.
- Not "no losses": 5 filled orders cannot speak to a 1-in-1,600 loss rate.
- Not a CANDIDATE and no cell for the confirmation run; the t1-30s 0.990 200 USD cell rests on one market (100% of
  its result) and on through-prints.
- The 95.59% side match in the fill zone is a post-hoc population on 25 of 39 hours; it may motivate a new protocol,
  not this verdict.
