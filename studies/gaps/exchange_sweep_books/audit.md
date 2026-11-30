# Audit: exchange sweep from the book (studies/gaps/exchange_sweep_books)

Auditor: independent agent with a fresh context, 2026-11-30 15:15-15:45 UTC. Checklist: `docs/audit-checklist.md`.
Own code in `audit/` (does not import `sweep.py`, `meta.py` or `analyze.py`); raw archive hours downloaded again from
HF `chitoyuuri/polymarket-l2-v3-1-archive` (read 2026-11-30) into `data/exchange_sweep_books/raw/audit/` and deleted
after extraction. Author's per-hour tables (`data/exchange_sweep_books/hours/`) and family labels
(`meta/markets_main.parquet`, slug and market type only) were read as data.

## Verdict: WEAKENED

The negative answer survives: I found no family where a follower that reacts a few seconds late can take stale
orders at a profit that has been shown to hold. But the study's stale-money and upper-bound tables count about half of
the confirmed events as zero because of a code bug. Every dollar figure in Tables A and B, in the deep dive and in
the headline is about 2x too low. The "nowhere" also covers only the protocol's own event definition and one trigger
rule. A second natural rule with no future information, which I added (follow the visible repricing itself), shows one
lead the study did not see: NHL match winner. It is weak, it depends on execution costs and it has not been tested
out of sample.

### Corrected headline

Over 240 hours (20-29 Nov 2026), 423,318 recorded markets and 97,731 repricing events (41,652 confirmed), no family
shows stale orders that a follower reacting 5 s late can take at a profit with a rule that uses no future
information and passes the protocol test, except the Dota 2 late-part pass, which I also treat as not confirmed. With
the schema bug corrected (estimate), the hindsight upper bound for a 50 USD order at 5 s is about **278k USD a week**
(reported 131k). Against the 60 s reference it is about **46k** (reported 21.9k), so the ratio is unchanged at -83%. The
stale stock is about **18.2M / 21.0M / 31.7M USD a week at 0 / 5 / 60 s** (reported 8.6M / 9.65M / 14.65M): it still grows
with the delay, so in live markets it is still hindsight about later news. The real-time two-print rule is unaffected
and reproduces: -9.2k USD a week across all families (reported -8.9k; the difference comes from per-market fee rates),
10,248 triggers. A post-hoc lead found by the auditor, NHL match winner (follow the repricing after a goal), comes out
at +0.4k to +1.3k USD a week across the exchange's NHL games depending on fill cost (83 games, 461 events, approximate
fills). On 5 replayed hours with exact book fills it made +353 USD from 65 fills, and one fill carries 61% of that. It
is momentum after goals, not unattended orders, and it needs a forward test before any money.

## Checks

### 1. Independent reproduction (checklist 6): passes for the protocol measures

`audit/recompute.py` reimplements sections 3-6 from the raw files: own canonical-token choice, own event detection,
own book replay on the receive clock in `row_ordinal` order (the author uses the venue clock plus the snapshot
receive time), own stale, upper-bound and real-time-rule code. It covers four families picked as the brief asks, plus NHL:
- most slow money: `sports_tennis_moneyline` (largest stale stock at 5 s);
- large family reported as fast: `weather_temp_high` (6,436 markets, 98% gone in 1 s);
- small family of my choice: `culture_post_counts` (278 markets, tweet counts);
- plus `esports_dota2` (the one formal pass) and `sports_nhl_moneyline` (see check 7).

Hours replayed: 19 (2026-11-20T01, 21T09, 21T13, 22T01, 22T11, 23T11, 23T13, 24T09, 24T13, 25T05, 25T10, 25T13,
26T02, 26T10, 26T11, 26T12, 27T07, 27T20, 27T22), chosen as the busiest hours of these families in both parts. Two more
hours (22T00, 26T01) were refused by HF with a rate limit; I did not retry them, following the lab rule.
`audit/compare.py` compares them with the author's per-hour tables (`audit/compare_rows.csv`):

| check over 30 family-hours with events | auditor | author |
|---|---|---|
| repricing events | 1,106 | 1,106 (equal in 30 of 30 family-hours) |
| confirmed / reverted / no reference | equal in 30 of 30 | |
| real-time triggers | 190 | 190 (equal in 30 of 30) |
| real-time rule P&L, 50 USD at 5 s | +411.6 USD | +412.4 USD |
| stale profit at 5 s, family-hours where the author kept the columns (14) | 445,048 | 446,082 (-0.2%) |
| upper bound 50 USD at 5 s, same 14 family-hours | 2,552.9 | 2,560.9 (-0.3%) |
| same measures in the other 15 family-hours (369 confirmed events) | 644,357 / 3,509.6 | **0 / 0 (columns missing)** |

The author's headline totals, re-aggregated with my own code from the author's tables (`audit/totals.py`), match
exactly: 97,731 / 41,652 / 42,209 / 13,870 events; stale 8,596,669 / 9,653,793 / 14,650,279 USD a week at 0 / 5 / 60 s;
upper bound 131,243 USD a week; ref60 21,840; 10,248 triggers. The book replay is sound: two different replay clocks
give the same stale stock to within 0.3%.

### 2. Bug found: half of the confirmed events have no stale or upper-bound numbers (serious; all of Tables A/B)

`sweep.py` line 621 writes the event rows with `pa.Table.from_pylist(ev)`, which takes the columns from the **first
row**. Reverted and no-reference events carry no stale, upper-bound or ref60 keys. So in every hour file whose first
event is not confirmed, those columns are dropped for all events. `analyze.py` then fills them with 0. Scan
(`audit/missing_cols.py`, output `audit/missing_cols.json`): 962 hour files, **20,420 of 41,652 confirmed events
(49%)** have no stale or upper-bound columns, spread over every family (tennis 1,504 of 2,592, Dota 2 270 of 569,
weather 1,384 of 3,867, NHL winner 183 of 317, ...). Example: author's `2026-11-25T10.sports.ev.parquet` has only
12 columns. My replay of that hour gives tennis stale profit at 5 s of 156,961 USD and an upper bound of 632 USD where the author has 0.
The real-time rule (`rt` files) is not affected, because all its rows carry the same keys.

Effect, estimated by scaling each family and part by (confirmed events) / (confirmed events with columns)
(`audit/fix_estimate.py`, `audit/fix_estimate.json`). This is valid because missingness depends only on the first row of a file:
- upper bound 50 USD at 5 s: 131k to about 278k USD a week; ref60: 21.8k to about 45.9k; the ratio stays at about -83%;
- stale stock per week: 8.6M / 9.65M / 14.65M to about 18.2M / 21.0M / 31.7M at 0 / 5 / 60 s;
- per family (early / late, USD a week, 50 USD at 5 s): tennis 12.1k / 10.7k to 27.3k / 27.1k; Dota 2 3.4k / 3.1k to
  6.5k / 5.7k; NHL winner 0.4k / 0.9k to 1.2k / 1.8k; weather high 0.4k / 0.7k to 0.6k / 1.1k;
- the protocol's "slow" screen: my re-application with the author's cluster counts adds `geopolitics` and removes
  nothing. The screen passes almost everywhere money trades, so the bug does not change the verdict;
- per-event figures in the deep dive ("5.17 USD per event" for tennis and so on) are also about halved;
- "gone in 1 s / 2 s" shares are ratios over the same subset, so they are unbiased but noisier.

The "tradable" decision rests on the real-time rule, which is unaffected, so no tradable family was hidden by this bug.
The same writer was used for the extension (2-6 Nov), so its stale and upper-bound numbers carry the same defect.

### 3. Look-ahead (checklist 1)

- Sections 4-5 (stale stock, upper bound) use the 10-minute reference by design and are labelled as upper bounds.
  Correct.
- Section 6 (real-time rule): the trigger uses the book at tau - 5 s, the 30 s before it, and trade prints up to tau.
  The fill uses the replayed book at tau + d + L, the mark the mid at tau + 600 s (or the resolution). No future
  enters the decision. Reproduced exactly (check 1).
- The event detection itself uses only data up to the detection row, so an event-follower built on it is free of
  look-ahead. That is the rule I added in check 7.

### 4. Execution, fees, sides (checklists 2-3)

- Sides: up move → ask levels of the canonical token, down move → bid levels (= offers of the other outcome at
  1 - p). Real-time P&L = shares x value - cost - rate x p(1-p) per share, with value = 1 - mark for down moves.
  Checked in code and reproduced.
- Fees: family rates as in NOTES.md (0.05 sports and esports, 0.01 weather and culture, 0.07 BTC 5m/15m before
  20 Nov 23:59). My independent fee table gives the same real-time P&L to within 3% in total.
- Fills: shown size only, after decision + taker delay (sports and esports 1 s, NBA 0, crypto up/down 0.25 s). Queue
  position is unknown and the shown size is taken as fully ours: optimistic, as the study states.
- Mirrored orders: one stored token per market. In my 19 hours the price_change rows of the non-canonical token were
  146 rows in one weather hour and 0 elsewhere, so no double counting and nothing material lost.
- Resolution: fills and stale levels after `market_resolved` are zeroed (addendum). Checked in code.

### 5. Statistics and protocol (checklist 4)

- protocol.md mtime 13:29:34 UTC, the same second as `run_main.pid` (main launch). The addendum text says
  "13:33 UTC", but the file was last saved at 13:29:34. This is a timestamp slip in the text: the file still predates every main-run
  output (first `hours/` writes after 13:29; outputs 14:46-15:15). The first launch (13:23-13:28, 16 hours) was
  deleted; I cannot verify that nobody looked at it.
- `sweep.py` was edited at 14:46 during the main run (split-file and crash fixes, 10 hours re-run). My reproduction
  matches early hours (20-24 Nov) and late hours (25-29 Nov) equally, so the measures checked did not drift between
  code versions.
- Variants: 5 delays x 1 trigger, reported. Errors are clustered by event key and time. Early and late parts are kept apart.
- Dota 2 pass: I agree with the author that it is not confirmed. Early part +27 USD a week, extension (2-6 Nov) -446
  USD a week. My exact replay of two Dota hours gives the rule +233 USD on 15 triggers, equal to the author's.

### 6. Data and coverage (checklist 5)

- Markets: all 18,240 markets in the lab's gamma listing that both opened and closed inside 20-29 Nov are in the
  recording (100%) (`audit/coverage.py`, `audit/coverage.json`).
- Dollar volume: recorded trade notional is 0.52 of gamma lifetime volume for those markets (180.6M of 346.6M USD),
  and the ratio is flat across families (0.45-0.60: sports 0.54, BTC 5m 0.49, weather 0.59, culture 0.60, finance
  0.55). This fits gamma counting both sides of a trade. No family is under-recorded relative to the others.
- Families that are empty or thin, not by recording loss: MLB (off-season), `culture_awards/music/gaming` and the
  `elections_*` split (the frozen sub_tag rule put them into `culture_other` / `elections_other`), `esports_lol`
  (19 markets, off-season), all `*_prop` families (nba_prop 21,860 markets, 10 events; soccer prop 81,035 markets,
  417 confirmed events), economy_fed (10 events), earnings (21 events a week), mentions (73 events a week). Ten days
  hold no big court ruling or election night (the extension covers 2-6 Nov for the small categories only).
- Blind spots of the event definition (protocol section 3: stable 30 s, pre-spread at most 0.05, mid between 0.05 and 0.95, jump of
  at least 0.05 within 5 s). Share of each family's trade notional printed while the canonical book was "thin" (spread above 0.05
  or mid outside 0.05-0.95), which this definition can never see: weather high **69%**, Dota 2 23%, tennis 19%, post
  counts 19%, NHL 8%. To test whether slow money hides there, I ran a relaxed definition on the same hours (60 s
  window, spread at most 0.20, mid between 0.02 and 0.98, no stability condition). It finds about 10x more events (tennis 6,475 against
  682; weather 3,090 against 251). The no-future follower on them loses heavily: tennis -10,222 USD on 5,499
  trades in 15 hours, weather -6,227 on 1,530, Dota 2 -2, NHL -10. Post counts made +111 on 39 trades (6 hours, noise). Weather's
  stale stock at 5 s against the 60 s reference on relaxed events is 26 USD in 6 hours. Slow money is not hiding in
  thin books, tails or slow drifts of these families.

### 7. A rule the study did not run: follow the repricing itself (auditor's variants, post hoc)

The study's only no-future rule triggers on two trade prints, which picks about 1 in 10 repricings (10,248 triggers
against 97,731 events). The repricing is visible in the book at detection. So I tested an event-follower: at
detection + 5 s + taker delay, buy up to 50 USD on the side of the move at no more than the best price at detection +
0.01, and mark at the mid 10 minutes later. Variants I ran, all reported here: (a) exact book fills on 19 replayed
hours; (b) an approximate version over all 240 hours and all families, with entry at the mid at detection + 0.01, 0.02 or
0.03 (`audit/momentum_all.py`, `audit/nhl_check.py`); (c) the relaxed events of check 6.

- Exact fills (`audit/summary_audit.json`): tennis -57 USD on 595 events (15 hours, 6 hours positive); weather
  -483 on 221 (0 of 6 hours positive); Dota 2 +78 on 38; post counts +1 on 24; **NHL winner +353 on 99 events, 65
  filled, 5 of 5 hours positive**. The largest single fill is +215 USD; without it the total is +139.
- Approximate, all families: -330k (early) and -281k (late) USD a week in total. Only **`sports_nhl_moneyline`** has a
  bootstrap lower bound above 0 in both parts: +1,275 [224, 2,437] early and +1,307 [254, 2,382] late (USD a week, 41
  and 47 game clusters). With entry at mid + 0.02: +820 a week; at + 0.03: +378, or +61 without the three best games.
  55 of 83 games and 9 of 10 days are positive. The gain sits where the side bought was at 0.50 or less (+1,349 of
  +1,517 USD summed over the sample). Fading the same events loses -3,108 a week. On the 3 replayed NHL hours, the approximate version overstates the exact
  fills by about 15% (339 against 294 USD).
- Reading: this is momentum after a goal (the price keeps moving for minutes after the first 5 s jump), not stale
  orders. It is one positive family out of about 60 non-empty families, found after looking. The 10-minute mark is not an exit:
  selling at the bid then costs another half spread plus fee, which is roughly the +0.03 case. The author's real-time
  rule in the same family is not significant (+92 USD a week; late at 1 s +289 [-5, 613]).

## What remains

- Stale money standing 5 s or more that a slow follower can take with no future information: **none confirmed** in
  any of the 97 families. The large stale stocks are in in-play markets (tennis, football, US college and pro sports,
  CS2, Dota 2, 5/15-minute crypto) and they are hindsight about later news. Corrected, they are about 2x the reported
  numbers, with the same conclusion.
- One lead, NHL match winner (follow the visible repricing after a goal). For an account of about 200 EUR with 20-50
  USD orders, capturing a fraction of the events at real fills and paying the exit: optimistically 100-400 USD a week
  at 50 USD orders, 40% of that at 20 USD, and possibly zero. It is unconfirmed, one fill can carry most of an hour,
  and it is post hoc. The expected value of trading it now cannot be told apart from zero.
- Dota 2 two-print follower: not confirmed (as the author says).

## To trade this live you would need

A frozen, pre-registered NHL rule (event = mid stable within 0.02 for 30 s with spread at most 0.05, then a jump of at least 0.05 within
5 s; buy at detection + 6 s at no more than the best price at detection + 0.01; fill-and-kill, 20-50 USD; exit by selling
at the bid 10 minutes later, or hold to resolution, chosen in advance). A zero-money forward log from a WebSocket
recorder in AWS eu-west-1 (Serbia is not geoblocked; London matching is a few ms away) that records the live book at the
fill second, the real fill against shown size and the exit price. Stop after at least 150 events or 40 games
(about two weeks of the NHL season), or at a paper loss of 150 USD. Pass only if the cluster-bootstrap (by game) lower
bound of the net P&L after the exit is above zero and no single game carries more than 25% of it. Fix the study's
writer bug (`from_pylist` with an explicit schema) and re-run analyze.py before Tables A and B are quoted anywhere.

## Checked and clean

Event counts, confirmation, triggers and real-time P&L (exact in 30 of 30 family-hours); book replay (two clocks agree
to 0.3%); sides and fee formula; no look-ahead in the real-time rule; mirrored rows; coverage of markets (100%) and
volume (flat across families); headline totals re-aggregated exactly from the author's tables.

## Files

`audit/recompute.py` (raw-data recomputation), `audit/compare.py` and `audit/compare_rows.csv`, `audit/totals.py`,
`audit/missing_cols.py` and `.json`, `audit/fix_estimate.py` and `.json`, `audit/momentum_all.py` and `.json`,
`audit/nhl_check.py`, `audit/coverage.py` and `.json`, `audit/summarize.py` and `audit/summary_audit.json`,
`audit/fetch.sh`. Per-hour outputs in `data/exchange_sweep_books/audit_out/`. Raw files deleted after the run.
