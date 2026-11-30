# Audit implementation notes (written before any audit result was seen)

Auditor, fresh context. Started `date -u` 2026-11-30 22:02:19 UTC. protocol.md sha256 at start
16661139de7a92cf9016a3143b9e71c61429a4526346c668ea41209d107f3a6d (= HEAD version, `git diff` empty).

Reproduction hours fixed before opening per-event columns (only `tag` and `in_sample` of out/events.csv were read):
the 6 processed hours with the smallest sha1(tag) holding at least one out-of-sample event row:
2026-09-16T23, 2026-10-18T05, 2026-09-19T23, 2026-08-29T23, 2026-09-19T15, 2026-10-12T17 (audit/repro_hours.json).
Downloaded with own fetcher (audit/fetch.sh) together with the next hour (opening state, for exits / order moments past
the hour end) and the previous hour (prints only, for pre-windows and the 600 s block).

Choices where the protocol leaves room (most conservative / most literal):
1. Market universe, token ids, matching delay and fee rate are taken from data/soccer_follow_books/markets.parquet
   (gamma data, not the author's code). The family rule is attacked separately against exchange_sweep_tapes/families.py.
2. Prints: last_trade_price rows of token0 or token1, implied p0 (token1 print q -> 1-q), receive clock
   timestamp+recv_lag_ms, sorted by (recv, timestamp, row_ordinal). No de-dup.
3. Pre-window [t-300 s, t) strict on the right; stable: n>=5, max-min<=0.04+1e-9; L = median; 0.05<=L<=0.95.
   Start = |p - L| >= 0.03-1e-9 at a print not blocked (blocked while t <= previous event t0 + 600 s).
   Window [t0, t0+D] inclusive; event if some |p-L| >= 0.10-1e-9; direction = sign of the largest |dev| (first on ties).
   Limit: up = max p0 in window; down = 1 - min p0.
4. Order at q = t0 + D + delay. Alive: any row of either token or the market received in [q-60 s, q].
   Resolved: market_resolved row with recv <= q.
5. Book: stored asset = token with most price_change rows in the hour; state at q = latest `book` row received by q
   (max venue timestamp) in the hour that contains q, else that hour's opening_state; then every price_change of the
   stored asset received by q with venue ts >= base ts (opening state: hour start), in (ts, row_ordinal) order;
   size 0 removes a level. Up buys token0 asks <= limit; down buys through token0 bids >= 1-limit at 1-bid.
   Budget = shares*price <= B; fee rate*p*(1-p)*shares on top.
6. Exit at t0+600 s+delay: resolved by then -> result, no fee; else sell into the replayed book of the hour that
   contains the moment (next hour from its own opening state and rows), fee per level, rest held to gamma result.
7. Comparison is event-by-event on (slug, t0) for D=5; numbers compared to 1e-6 relative where possible.
