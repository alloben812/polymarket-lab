# Audit of rewards_yield_map: implementation notes (written before audit results were seen)

Start 2026-11-30 21:33:55 UTC (date -u). protocol.md sha256 at start 5ae36626d55c4b28d6a05e2ef036b949da832905a6eedee20b9ce58c32c24cdb, git diff empty.

1. Sample. Candidate market-days = rate >= 20 by the protocol snapshot rule, computed by my own code (a0_sample.py) from the two
   raw snapshots; ordered by sha1("<cid>|<day>"); order fixed in data/rewards_yield_map/audit/sample_order.json
   (sha256 f8a134829f00e7b8...) at 21:34:47 UTC before any per-market output was opened. The 12 = the first 12 in that order
   that are in the author's universe file (membership only; the 200-USD cost test is recomputed by my replay). None of the first
   12 candidates was outside the author's universe.
2. Source of rows. Re-downloading all 24+ hours of every sample market (about 430 MB an hour) does not fit the 60-minute clock
   next to another agent on the same host. Conservative substitute: my replay reads the author's per-hour extracts
   (ext/, rows copied unchanged by s3_fetch_extract.py), and the extracts are checked against the raw archive for two hours
   (2026-11-28T12, 2026-11-29T03): row counts per sample market and event type, raw files deleted after counting.
   If the counts differ, the reproduction is reported as resting on a faulty extract.
3. Replay (my own code, no import of the author's functions): YES-token book, NO rows mirrored; an event is visible at grid
   instant S (30 s grid) when its receive time <= S; events visible at S are applied in venue order (ts, book before
   price_change, row_ordinal). Quality gate and tick as weather 4.2. Where my reading differs from the author's ffill
   (a row with later venue time but earlier receive time), mine is kept and differences are reported, not reconciled.
4. Quoter: half band and k=0, sizes = min size, flat -> both or none, unpaired -> only the lacking side at the same placement
   rule; fills P (strict) / O (touch) on prints of (t_m, t_m+60 s], full size; quote filled before t_m+30 s does not score.
   Reward per minute = R/1440 x share, share with our quotes in the adjusted midpoint. Compared per market-day: competitors'
   median score, median share, raw reward (before 1-USD rule), fills.
5. Re-aggregation from the author's universe_market_days.csv with my own code: variant means over all universe market-days of
   the period, t by event = (sum net per event) ratio estimator with cluster-robust se (my own formula:
   se^2 = G/(G-1) * sum_g (y_g - b n_g)^2 / (sum n_g)^2).
6. Attacks use the author's account fill/reward files; any result that depends on markets with competitors' median 0 is
   reported both with and without them. Conservative reading where the protocol is silent: the account's reward from a
   market where we would be the only maker in the band is the least trustworthy part (adjusted midpoint set by our own quotes).
7. Data API check: 10 markets of my own choice = the account's reporting-period markets first (they carry the verdict), then
   by sha1 order; /trades?market=<cid> public, 1 request per 2 s, stop on repeated 429.
