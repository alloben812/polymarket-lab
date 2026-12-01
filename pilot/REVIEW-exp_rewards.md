# Independent safety review of `pilot/exp_rewards.py` (first to eighth review, 2026-12-01)

## Current verdict (eighth review, version 1.5 after fixes): PASS

There is no blocker and no major finding. There are 2 minor findings (K1, K2) and 3 nits (K3-K5). Details are in
"Eighth review (version 1.5, after fixes)" at the end of this file.

- J1-J4 of the seventh review are closed. Each new selftest case fails when its rule is taken out on a copy (18
  reverts). The carried-exposure case, which the builder did not revert, also fails.
- No cap constant changed. Outside `pilot/` the builder changed nothing. Selftest: **209 checks; ALL PASS**.
- **Minor K1.** The cross-run history refuses the earlier wide-book market only while the new config still sets
  `wide_book: true` on it. Suppose run 2 lists the same market with the flag removed, and its book has narrowed to
  two bands. Then it is quoted as an ordinary market and re-enters the filled side. On a copy, Yes was filled 20 of
  20 in run 1 and run 2 placed Yes and No again: worst case 19.20 > 12. The session cap of 30 still holds. This needs
  an operator to edit the config against the protocol. The fix is 3 lines.
- **Minor K2.** The history is keyed by experiment name, which the builder disclosed. The guide does not tell the
  operator to keep the name for the whole session.

## Seventh-review verdict (superseded, version 1.5 before fixes): NEEDS_WORK

There is 1 major finding (J1), 3 minor findings (J2-J4) and 2 nits (J5, J6). Details are in "Seventh review
(version 1.5)" at the end of this file.

- H1-H3 are closed. The format guard and every in-session rule of the wide-book market hold in the fake exchange.
  Each new rule I took out on a copy made the selftest fail, except one redundant line (J5).
- No cap constant changed. Outside `pilot/` the builder changed nothing. Selftest: **196 checks; ALL PASS**.
- **Major J1.** The wide-book rules apply only within one run. A restart forgets them:
  - After a fill the market is quoted again. In the fake exchange, run 1 had Yes filled 5 of 20 and retired the
    market. Run 2 places Yes and No again, with Yes back on the filled side, worst case 12.00.
  - The reference book of rule (c) is lost: run 2 measures moves from whatever book it finds.
  - Run 2 may also name a different market as wide-book, so one live session can have two.

  The 12 and 30 pUSD caps still hold across runs, because carried exposure is counted. What breaks is rule (b),
  "no further order in it", and addendum 2's "no re-entry on a filled side". The guide tells the operator to start
  again after some stops.

## Sixth-review verdict (superseded, version 1.4): PASS

There is no blocker and no major finding. There are 2 minor findings (H1, H2) and 1 nit (H3). Details are in "Sixth
review (version 1.4)" at the end of this file.

- G1-G4 of the fifth review are closed. Each of the three new selftest cases fails, and only it fails, when its fix is
  reverted on a copy.
- No cap constant changed. Outside `pilot/exp_rewards.py` and `pilot/EXP-REWARDS.md` the builder changed nothing.
  Selftest: **163 checks; ALL PASS**.
- **Minor H1.** Since G1, Ctrl+C also goes through the program's handler, and that handler calls `out()` after it
  has set all three signals to ignored. If `out()` raises there (log write fails, re-entrant stdout write), the
  exception replaces `KeyboardInterrupt`. Inside one of the `except Exception` blocks around exchange calls it is
  swallowed as an API error, and the run goes on with Ctrl+C, `kill` and SIGHUP all ignored. Shown on a copy;
  version 1.3 did not have this for Ctrl+C.
- **Minor H2.** The G3 rule covers only the `order` record. A `cancel` record with `closed: true` and state MATCHED
  is still terminal, so a stale matched size written there lowers what a later run carries (2.40 instead of 9.60).
- **Nit H3.** Two docstring lines are now longer than the file's line width.

## Fifth-review verdict (superseded, version 1.3): PASS

There is no blocker and no major finding. There are 3 minor findings (G1-G3) and 1 nit (G4). Details are in "Fifth
review" at the end of this file.

- F1-F4 of the fourth review are closed. Each new selftest case fails when its fix is reverted on a copy.
- I ran 18 signal orders on a copy. The STOP file, Ctrl+C, SIGTERM, SIGHUP, an Exception and a BaseException each
  came first. All three signals then arrived during the cancels, both with confirmed cancels and with cancels that
  were never confirmed.
  - In every order, each order ended cancelled with confirmation, or was named in `still_live` and carried in full.
  - In every order, there was exactly one session-end record and all three handlers were restored.
  - Version 1.2 fails 7 of these orders. Version 1.3 passes all 18.
- No cap constant changed. Selftest: **160 checks; ALL PASS**.
- **Minor G1.** A first Ctrl+C still goes through Python's default SIGINT handler. A SIGTERM or SIGHUP that lands in
  the microseconds before `ignore_stop_signals()` has run in the except branch still escapes. The window can be
  closed by installing the program's ignoring handler for SIGINT too.
- **Minor G2.** During the stop, `kill` and closing the window now do nothing either. The guide does not tell the
  operator what to do if the stop hangs.
- **Minor G3.** For a MATCHED status, the F3 record trusts `size_matched`.

## Fourth-review verdict (superseded, version 1.2): PASS

There is no blocker and no major finding. There are 2 minor findings and 2 nits. Details are in "Fourth review" at
the end of this file.

- R1 is fixed. The 30 pUSD worst-case cap now covers all live runs together. A new live run reads the earlier live
  records and carries their exposure. The carried amount is never lower than what the earlier run held in memory.
  The second run in the selftest is refused at 14.40 + 15.90 = 30.30.
- R2, R3 and R4 are fixed. Each fix has a selftest case, and that case fails when the fix is reverted.
- **Minor F1.** If Ctrl+C comes first, a SIGTERM or SIGHUP during the cancels still escapes. For example, the
  operator presses Ctrl+C and then closes the terminal window. Orders stay live until their GTD end (at most
  15 minutes). There is no session-end record and no warning. The cap holds.
- **Minor F2.** One weakening of the cross-run count survives the selftest: treating a cancel record without
  `closed: true` as terminal.

The cap holds on every exposure path I walked: a new order, a re-quote, a partial fill, a timed-out post, an
unconfirmed cancel, two markets filling in the same cycle, a stop signal during the post, and a restart.

## Third-review verdict (superseded, version 1.1, worst-case cap): NEEDS_WORK

There is 1 major finding and there are 3 minor findings. Details are in "Third review" at the end of this file.

Within one run of the program, the 30 pUSD worst-case cap holds on every path I could build. That covers a new
order, a re-quote, a partial fill, a timed-out post, an unconfirmed cancel and two markets filling in the same cycle.

The cap does not hold across runs:

- **Major R1.** Each new run of `run --live` starts with a worst case of 0. Fills from earlier runs of the same
  measurement are ignored, even when they are in the same record file. Three runs in a row, each one inside its own
  cap, bought Yes for 86.40 pUSD in total.

The minor findings:

- An order can stay live after exit without a warning. This happens when a timed-out post is listed late at the
  shutdown, or when a stop signal arrives during the post itself.
- Six selftest mutations survive. None of them opens a cap at the last check before signing.

The verdicts below are kept as history.

## Second-review verdict (superseded): PASS

No blockers and no major findings remain. Both majors from the first review (M1 and M2) are fixed, and each fix has a
selftest that fails when the fix is reverted. All 7 first-review minors that needed a code change are fixed. There
are 6 new minor or nit findings, listed in "Second review" at the end. None of them lets the program spend past a
cap, take liquidity, sell, go live without `--live`, or leak a key or an address. The verdict and findings of the
first review below are kept as history.

Reviewer: Claude (fresh context, did not write the program). Scope: `pilot/exp_rewards.py` (2,174 lines),
`pilot/EXP-REWARDS.md`, `pilot/experiments/rewards/rewards-example.json`, and the helpers it imports from
`exp_bids.py` and `smoke.py`, read against the task rules and against `exp_bids.py`. Nothing in the program, the
guide or the config was changed. Mutations and scenario tests ran on copies in a scratch folder.

## First-review verdict (superseded): NEEDS_WORK

There are no blockers and 2 major findings. Both are small fixes.

On every path I could build, the program cannot sell, cannot take liquidity, cannot sign a non-GTD order or an order
that lives longer than 15 minutes by the local clock, cannot go live without `--live`, and cannot go over the
per-order, per-market, total-resting or filled-notional caps.

- Only one line posts: `env.post`, line 691.
- It is reached only through `Session.place`. That method runs `check_caps` (STOP file, end time, 50 h, 30 / 55 / 150
  / 100 caps, 2,000 placements a day) just before signing. After signing, `guard_signed` checks the signed object:
  BUY, maker amount <= min(30, planned), post-only, the token, GTD, the planned expiration, and expiration <= now +
  900 s.

The two major findings are about what happens at and after the stop, not about spending past a cap:

- **M1.** An order whose post timed out can be found and adopted during the final reconcile. It is then never
  cancelled. It stays on the book after the program exits, and any fill on it is never recorded.
- **M2.** The loss stop marks positions at a stale midpoint when the book of a held market becomes one-sided, or when
  the market is retired. A crash in exactly those conditions goes unseen by the stop.

## Major

### M1. Orders adopted in the final reconcile are never cancelled (lines 1020-1036, 776-825)

`shutdown()` runs the cancel loop first: `close_quotes` × 6 attempts, 5 s apart. Only after that does it call
`reconcile(m, final=True)`.

A post-error quote has no order id. `close_quotes` cannot cancel it and leaves it in `left` (line 755). If the final
reconcile then finds it in the open orders, it takes the id and sets `status="posted"` (lines 801-804). It is now
in `known`, so it is not treated as a stray (line 794). No cancel follows: `shutdown` only reports it as `NOT
confirmed closed` (line 1035).

The scenario where this happens is the normal way such a session ends:

1. The exchange is in trouble.
2. Posts time out, but the orders do rest.
3. `open_orders` fails during the session.
4. After 10 failures in a row, the session stops.
5. By the time of the final reconcile, the API is back.

Scenario S1 below reproduces it: both post-error orders are adopted at the end, nothing cancels them, and 2 orders
stay live on the (fake) exchange after exit. They expire by GTD within about 13-14 minutes. In that time they are
unattended: a fill on them never reaches the records or the end-of-session position.

`EXP-REWARDS.md` line 112 says the opposite: "Если нашла — снимает как обычную".

Fix: in `shutdown`, run `reconcile(m, final=True)` before the cancel loop, or inside every attempt. Then call
`close_quotes` again for quotes that got an id. Add a selftest like S1: post raises after storing,
`open_orders` fails until the stop. Then assert `not env.live_orders()` after exit.

### M2. The loss stop uses a stale midpoint for a one-sided book and for retired markets (lines 588-604, 831-833, 879-882, 1003-1006)

`positions()` marks every filled position at `m.last_mid`. `last_mid` is updated only in `cycle_market`, and only
when the adjusted midpoint is defined or the raw book is two-sided (lines 879-882). As a result:

- **The held side's book loses one side.** The typical case is a crash: the Yes bids vanish, and only asks at a few
  cents remain. `last_mid` keeps its old value, and the position stays marked at the pre-crash price.
- **A retired market** (off the reward list, closed, now within 7 days of its end, or now tagged sports) returns at
  line 831 before reading any book. Its `last_mid` never changes again for the rest of the session (up to 50 h),
  while its positions are held.

Scenario S2: two markets, Yes 47 shares filled in each (45.12 pUSD). The Yes book then becomes one-sided, with asks
at 0.03. The program computes the loss as -1.88 (a gain) at mark 0.50, while the position is worth about 2.82, a loss
of 42.30. The session runs to its end time with no loss stop.

Scenario S3: the same fills, both markets are retired at the 30-minute re-check, then the price falls to 0.05. The
program computes -1.88, while the loss at the true midpoint is 40.42. No stop.

The worst case still cannot pass the 100 pUSD filled cap. But the 30 pUSD loss stop, which the task lists as a hard
cap checked every cycle, is blind in exactly the conditions it exists for.

Fix:
- Keep reading both books every cycle for any market with a position, retired or not.
- When the book is not two-sided, mark conservatively: use the best bid of the held token, or 0 if it has none. Do
  not keep the last midpoint.
- Optionally, when the mark is undefined for more than N cycles, stop.
- Add selftests for S2 and S3.

## Minor

1. **The GTD life depends on the local clock (lines 668, 644).** The expiration and the guard both use `time.time()`.
   With a local clock 10 minutes fast, the signed expiration is 24 minutes past exchange time (S5). The 15-minute
   rule, and the M1 exposure, then stretch by that offset. The clock-jump check sees only jumps, not a constant
   offset. `exp_fav.py` already has a precedent (`server_time` / `check_server_time`, GET /time, refuse orders above
   a max offset). Fix: at start and every 30 min, refuse or stop when |local − server| > 30 s.
2. **No selftest covers the crossing refusals (lines 299-302).** Mutations that delete the Yes cross check or the
   No cross check survive the selftest. The path is reachable: a small ask below the size-adjusted ask, as in S4,
   where the check correctly refuses. Post-only is the backstop (the exchange rejects, and rejections feed the
   10-minute stop). Add two `analyze` cases.
3. **The per-order check in `plan_market` (line 391) is not tested on its own.** The min-size 70 case is also caught
   by the 55 per-market check, so deleting line 391 survives the selftest. `check_caps` still enforces 30 per order
   at the last step. Add a case where one order is above 30 and the pair is under 55, for example by raising the
   Yes-side price.
4. **Redundant checks that no test can tell apart.** The 50-hour check in `check_caps` (line 616) is shadowed by
   `end_ts = min(end_ts, start + 50 h)` (line 515), which is tested. The `order_type == "GTD"` check (line 640) is
   shadowed by the planned-expiration equality check. Neither is a hole. Note them so a later edit does not take out
   the real check thinking the other one covers it.
5. **Post errors do not feed the stop counters (line 698).** `api_fail_consec += 1` runs without the threshold
   checks in `api()`, and nothing is appended to `api_fail_times`. Each post error retires its side, so the effect
   is bounded. For consistency, route it through the same counter-and-stop code.
6. **The sports filter passes futures when the tags are missing.** `category_refusal` returns "" for "Will the
   Lakers win the 2027 NBA Finals?" or "Will Real Madrid win La Liga 2026-27?" with empty tags. It refuses them when
   gamma returns `sports` / `nba` tags. Fix: refuse when the tag list is empty, which means the market cannot be
   classified, and add league words (nba, nfl, nhl, mlb, premier league, la liga, champions league, ...) to
   `CATEGORY_WORDS`.
7. **SIGTERM and SIGHUP are not handled.** Only Ctrl+C reaches `shutdown`. Closing the terminal or a `kill` leaves
   orders until GTD. `EXP-REWARDS.md` line 104 mentions only `kill -9`. Same as in `exp_bids.py`. A two-line
   handler that raises `KeyboardInterrupt` would cover it.
8. **The per-market credited column is native rewards only (lines 445-449).** `list_user_earnings_for_day` in SDK
   0.20.1 has no `sponsored` parameter. By the other window's notes (`latency/rewards/earnings_api.md`), the
   per-market endpoint returns native rows by default. The day total is read with `sponsored=True` (native +
   sponsored). Meanwhile `reward_info` sums every rewards config in force. In a sponsored market, per-market
   "credited" can look low against the estimate. Say so in the report header and the guide, and compare day totals.
9. **The example config is at `experiments/rewards/` instead of `experiments/` (departure stated by the builder).**
   The reason checks out: `exp_bids.py` line 1244 globs `experiments/*.json` as its own configs. Fine as is.

## What I checked and ran

- **Selftest:** `.venv/bin/python -I exp_rewards.py selftest` reported **102 checks, ALL PASS** (about 3 s). A first
  attempt with the system `python3` failed on the missing `eth_account`. That run only wrote the header line to the
  log.
- **Dry run on the example config:** refused with "condition_id is a placeholder" (exit 2).
- **Dry run with valid-format ids and the network cut** (proxy 127.0.0.1:9, no key file): it used a throwaway key,
  the geoblock check failed and was only reported, each market was refused as "check failed (TransportError)", then
  "no market passed the checks" (exit 2). No public or authenticated request reached the exchange. The `.dryrun.jsonl`
  it wrote held no key or address, and I deleted it. The selftest and the two dry runs appended lines to
  `pilot/out/exp-rewards-20261201.log`, as the builder's own runs did.
- **Mutation tests** (copy in scratch; each mutation deletes or weakens one check, then the copy's selftest runs).
  - Killed:
    - `check_caps`: per-order, per-market, total resting, filled (removed, or without the resting part), daily
      placements, STOP file, end time.
    - Session end cap at start + 50 h.
    - Guard on the signed order: min(30, planned), post-only, expiration > 900 s, token.
    - Loss stop, no re-arm, the 30-s re-quote limit, and "place even if the cancel was not confirmed".
    - STOP in the cycle, the 2 x band spread rule, the category filter, `plan_market` per-market and 7-day checks.
    - Balance at start and every 5 min, geoblock before the first order and every 30 min.
    - Clock jump, loop pause, cancel of a partially filled remainder, open orders at start, stray cancel at the end,
      "absent post-error counts as filled".
    - `MAX_MARKETS`, unknown config key, shared `exp_bids` lock, the 10-minute API error count, the rejection stop,
      address scrubbing.
  - Survived: the Yes and No cross checks (minor 2), `plan_market` per-order (minor 3), the 50-h check in
    `check_caps` and the GTD order-type check (both redundant, minor 4).
- **Scenario tests** (unmodified copy, fake exchange from the file itself):
  - S1: an order is adopted at the final reconcile and left live (M1).
  - S2: a one-sided book after a fill (M2).
  - S3: a retired market after a fill (M2).
  - S4: a crossing case that is reachable and refused.
  - S5: clock offset (minor 1).
- **Read line by line against the rules:**
  - Signing hard-wired to post-only BUY with an expiration (`exp_bids.RealEnv.sign`).
  - `RealEnv.post` calls `post_order` once (4xx = rejected; timeout / 5xx / 429 = unknown, which becomes post-error).
  - A cancel counts only for ids the exchange returns in `canceled`, and a quote is closed only on a terminal state
    read afterwards.
  - Never two orders on one side: a re-quote waits for a confirmed close.
  - Placement at half the band, rounded away from the midpoint, refused outside the band.
  - The adjusted midpoint excludes our own orders, and the score midpoint includes them.
  - The filled cap is `filled + all resting + new <= 100`, so the 150 cap never binds.
  - The placement count is read from the live files and written before the post.
  - Locks: its own and the shared `exp_bids.live.lock`. A live start is refused when open orders exist.
  - Records go through `scrub` (secrets plus any 40-hex string), order ids and condition ids (64 hex) are kept, and
    the key, wallet and signer are registered as secrets.
  - No home path appears in the code, the guide or the config. No 40-hex address appears in them.
- **Not tested:** anything against the real exchange. No request was sent with the SDK, because its User-Agent is not
  `research-probe/1.0`.

## Second review (2026-12-01, after the builder's fixes)

Reviewer: Claude, a fresh context that did not write the program and did not do the first review's edits. I read
`pilot/exp_rewards.py` (now 2,517 lines) in full, line by line, against the task rules, `exp_bids.py` and the first
review. I also read the "Builder's answer" section in `EXP-REWARDS.md` and the example config. I changed no file
except this one. Mutations ran on a copy in a scratch folder. `git status` shows that `exp_bids.py`, `exp_fav.py`,
`exp_release.py` and `live/` are unchanged.

### Verdict: PASS

No blocker and no major finding.

### First-review findings, checked against the current code

| # | Finding | Status | Evidence |
| - | - | - | - |
| M1 | Order adopted in the final reconcile never cancelled | **Fixed** | `shutdown()` line 1165 runs `reconcile(m, final=True)` before `close_quotes` in each of the 6 attempts. An order adopted in attempt k is cancelled in attempt k, including the last one. New selftests S1 and S1b. When I reverted the code to the old order (reconcile once, after the loop), both tests fail with "live after exit 2". |
| M2 | Loss stop marks at a stale midpoint (one-sided book, retired market) | **Fixed** | `set_mark` (line 640): adjusted midpoint, else each token's best bid without our own order, else 0. It never uses `last_mid`. Retired markets with a position are read every cycle (`mark_from_books`, lines 910-914 and 941-942). New stop when a position has had no book read for more than 300 s (`check_marks`, line 1039). Tests S2 and S3 kill the mutations "fallback = last_mid" and "retired: no book read". The 300 s age stop has its own unit test, which kills the mutation that removes it. |
| m1 | GTD life depends on the local clock | **Fixed** | `check_server_clock`: GET /time at start (unreadable or more than 30 s off: refused) and every 30 min (too far off: stop). With 30 s allowed, the life by exchange time is at most 840 + 30 = 870 s, which is 15 min or less. 4 tests. Mutations that remove the start check, the loop check or the limit are killed. Not tested against the live endpoint (the builder says the same). |
| m2 | No test for the crossing refusals | **Fixed, one gap** | The Yes cross test and the No-book cross test kill their mutations. The No cross clause on the Yes book (`nt >= 1 - raw_bid`) still survives, see nit N5. |
| m3 | Per-order check in `plan_market` not tested alone | **Fixed** | Case min size 42 at mid 0.75: Yes order 30.66 > 30, pair 40.32 < 55. The mutation is killed. |
| m4 | Redundant checks | **Fixed** | Comments at lines 691-692 and 717-718 name the check that actually holds. |
| m5 | Post errors skip the stop counters | **Fixed** | `api_failed()` is shared by `api()`, post errors and the re-check. Test "post errors feed the 10-minute error window". The mutation is killed. |
| m6 | Sports futures pass when the tags are empty | **Fixed** | Empty tags are refused (line 362). League and tournament words were added to `CATEGORY_WORDS`. Tests for NBA Finals, La Liga and no tags. |
| m7 | SIGTERM and SIGHUP not handled | **Fixed** | `install_stop_signals()` raises `KeyboardInterrupt` on the first signal and ignores repeats. `ExpOut` survives a closed terminal. Tests send real SIGTERM and SIGHUP to the process: every order cancelled, exit code 130, handlers restored. Without the handler the selftest process dies from the signal (rc -15). |
| m8 | Credited column is native rewards only | **Fixed** | The column is renamed `cred.nat`, the header explains it, and the report compares day totals (native + sponsored) with the summed estimate. |
| m9 | Config location `experiments/rewards/` | Accepted | Unchanged. `exp_bids.py` globs `experiments/*.json` as its own configs. |

### New findings (all minor or nit)

**N1 (minor). A retired market never runs `reconcile`, so a post-error order there is not watched until shutdown.
Lines 910-914.** For a retired market, `cycle_market` returns before step 1. That skips `reconcile(m)`, so a quote
whose post timed out stays without an id. `close_quotes` cannot cancel it (line 834). If the order does rest, it lives
until GTD (up to about 13 min) or until shutdown, whichever comes first. A fill on it is invisible to the loss stop,
because it is counted as resting, not as a position. The caps still hold: it counts as resting, and the filled cap
counts resting as if filled. The exposure is one order of at most 30 pUSD for at most about 13 min. This was already
true before the fixes. Fix: call `self.reconcile(m)` in the retired branch before `close_quotes`.

**N2 (minor). A post-error order is judged "absent" on a single open-orders read about 10 s later. Lines 861-894.**
If the exchange stored the order but does not list it yet, the program records an assumed full fill and never quotes
that side again. The order itself is not known to the program. It is cancelled only as a stray at shutdown
(`final and stray`, line 895). Until then it rests unattended, for up to its GTD life. A real fill on it is not
recorded, and the assumed fill pollutes the fill-rate count in `report`. The accounting stays conservative, since the
full notional is counted as filled. Fix: require absence on 2 or 3 reads at least 30 s apart before assuming a fill.
Cancel unknown open orders on the market's tokens in every reconcile, not only the final one (one runner per account
holds).

**N3 (minor). The loss stop runs after the market's quoting step. Lines 966, 1024, 1141.** `set_mark` runs before
the quoting in `cycle_market`, but `check_marks` runs only after `cycle_market` returns. In the cycle where the loss
first reaches 30 pUSD and the midpoint is still defined, the program can still post one re-quote on the unfilled side
of that market. The stop then cancels it within the same loop. No cap is passed, but the loss stop should come before
new orders. Fix: call `check_marks()` right after `set_mark`, and skip quoting when it stops. Or add the loss check to
`check_caps`.

**N4 (minor). A second Ctrl+C during shutdown cuts the cancel loop short. Lines 1297-1300, 1323-1327.** Repeated
SIGTERM and SIGHUP are ignored, but SIGINT is not. A second Ctrl+C while the orders are being cancelled raises
`KeyboardInterrupt` inside `shutdown()` and exits with orders left until GTD. `exp_bids.py` behaves the same way.
Fix: in the handler and at the start of `shutdown`, set SIGINT to ignored as well. Or tell the operator in the guide to
press Ctrl+C once and wait for `session ... done`.

**N5 (nit). Test gaps the mutations show.**
- The test labelled "No cross check, Yes book" (line 1734) gives a No book with an ask at 0.44, so the No-book clause
  refuses it. With the Yes-book clause `nt >= 1 - raw_bid` deleted, the test still passes. On a real exchange the two
  books mirror each other, so the clauses are equivalent. Fix: give that case an empty No book.
- The sports-tag-only path (`tags & SPORTS_TAGS`) has no test. Every sports case is also caught by a word or by the
  empty-tag rule. Fix: add a case with tags `["sports", "nba"]` and a neutral question.
- The subtraction of our own order in the fallback mark (line 655) has no test. It matters when a partly filled
  remainder's cancel is not confirmed: without it, the held token is marked at our own bid.

**N6 (nit). The guide's main text is stale in two places.** The caps table still says the loss stop marks "по текущей
середине", and the stop table still names only Ctrl+C. The appended "Builder's answer" corrects both and says it
overrides the text above. An operator reading from the top meets the old text first. When edits to the body are
allowed, fix both lines in place. Separately, the stray record is written once per shutdown attempt when a stray's
cancel is not confirmed, which gives duplicate `stray` lines (cosmetic).

### What I ran

- **Selftest:** `pilot/.venv/bin/python -I pilot/exp_rewards.py selftest` reported **122 checks, ALL PASS** (3.5 s).
  `python3 pilot/exp_rewards.py selftest` with the system Python stops with `ModuleNotFoundError: eth_account`. The
  SDK and its dependencies live only in `pilot/.venv`.
- **Dry run on the shipped example config:** refused, "condition_id is a placeholder", exit 2.
- **Dry run with valid-format ids** (scratch config, network cut through proxy 127.0.0.1:9, no key file): it signed
  with a throwaway key, reported that the geoblock check failed, refused each market as "check failed
  (TransportError)", then "no market passed the checks", exit 2. Nothing authenticated was sent. In dry-run the
  /time check, open orders, balance, cancel and post are not called. The `.dryrun.jsonl` it wrote held only
  `market-check` lines, with no key or address, and I deleted it.
- **Mutations** (copy in scratch; one change each, then the copy's selftest):
  - Killed (30): the old M1 order (reconcile after the cancel loop), fallback mark = `last_mid`, retired market not
    read, mark-age stop, loss stop, server clock at start, server clock in the loop, the 30 s offset limit, post
    error not counted, empty tags allowed, Yes cross, No cross (No book), `plan_market` per-order, the 7-day rule,
    the 2 x band spread rule, `check_caps` per-order / per-market / total / filled / daily placements, guard
    expiration 900 s, guard post-only, signal handler not installed, stray cancel at the end, final reconcile
    skipped, no re-arm, open orders at live start, the 30 s re-quote limit.
  - Survived:
    - Reconcile moved after `close_quotes` but still inside the retry loop. This is harmless: the next attempt
      cancels the adopted order.
    - No `mark_from_books` in the retire-at-recheck branch. Redundant: the next cycle's retired branch reads the
      book.
    - The No cross clause on the Yes book (N5), the sports-tag-only path (N5), and the subtraction of our own order
      in the fallback mark (N5).
- **Read against the rules:**
  - Only post-only GTD BUY orders are possible. `env.post` is reached only through `Session.place`, after
    `check_caps` and `guard_signed`.
  - Every hard cap is a module constant, and neither the config (unknown keys are refused) nor a flag can reach it.
  - A cancel counts only for ids the exchange confirms. A re-quote waits for a confirmed close.
  - The loss stop arithmetic is value minus cost per side, with an absent post-error quote counted as a full fill at
    full notional.
  - Records go through `scrub`. The throwaway key, the wallet and the signer are registered as secrets.
  - No home path and no 40-hex address appear in the program, the guide or the config.
- **Not tested:** anything against the real exchange. That covers the GET /time response, gamma tags with
  `include_tag=True` (empty tags would make the refusal reject more markets, which is the safe direction), and the
  earnings endpoints.

## Third review (rework: worst-case cap)

Reviewer: Claude, a fresh context. I did not write the program and I did not do the earlier reviews or edits.

Scope, read against "Required changes" 1-6 of the rework task:

- `pilot/exp_rewards.py`, version 1.1, 2,832 lines.
- `pilot/EXP-REWARDS.md`.
- The example config.

How I worked:

- Read in full: caps, `Quote` and `Mkt`, `Session` (`check_caps`, `place`, `close_quotes`, `reconcile`,
  `cycle_market`, `check_marks`, `shutdown`), `_cmd_run`, the signal handling and `report`.
- Read the selftest where it touches the caps and N1-N6.
- Changed no file except this one.
- Ran mutations and scenarios on copies in a scratch folder. They used the file's own `FakeEnv`, with the geoblock
  call stubbed in the scenarios.
- Sent no request to Polymarket. The dry run with valid-format ids ran with the network cut.

### Verdict: NEEDS_WORK

1 major finding (R1) and 3 minor findings (R2-R4). There is no blocker.

Within one process, the worst-case cap is built correctly:

- Every order goes through `check_caps` before `env.sign`. `check_caps` computes the session worst case with the new
  order on its side.
- A live quote counts at its full notional. That covers resting, an unconfirmed cancel and a post error with an
  unknown outcome, so it is also the "filled in full" reading.
- A closed quote counts at what it filled. An absent post-error quote counts at its full notional.
- Retired markets stay in the sum.
- Fills only turn live notional into a cost that is not larger, so no fill can raise the worst case. Only a
  placement can, and every placement is checked.

The major finding is about what "session" means to the program: one process. The owner's limit is for the
measurement.

### Major

**R1. A restart gives a fresh 30 pUSD worst-case budget. Fills of earlier runs are not counted. (`Session.__init__`
lines 614-635, `_cmd_run` lines 1360-1428.)**

`Session` starts with empty `quotes` in every market. `_cmd_run` reads earlier records for only one purpose: the
2,000-a-day placement count. It never reads the `fill` records of earlier runs, including assumed fills. The live
start refuses when open orders exist, which covers resting orders across a restart, but not shares already bought.

Those shares are never sold by the program, so they are still exposed. The loss stop also restarts from 0.

Scenario (scratch copy, fake exchange, three runs of the same config and record name, each run 5 minutes, both
markets at minimum size 30, mid 0.50, Yes filled in both markets in every run):

- Each run ends with a session worst case of 28.80, within the cap.
- The three runs bought Yes for 3 x 28.80 = **86.40 pUSD**. If Yes loses in both markets, all 86.40 is lost.
- The same thing happens after a loss stop at 20: nothing stops the operator from starting again.

The guide invites restarts:

- The stop table: "Перед следующим запуском удалите файл".
- Builder's answer 3: "запустить снова".
- No line says that a second live run adds a new 30 to the owner's loss.

The rework task lists "a restart of the program within the same session records" among the paths to check. On that
path, the worst case of the measurement is 30 x the number of runs.

Fix, before the live run:

1. At a live start, read every live `exp-rewards-*.jsonl` file of this experiment, or of every experiment if the
   owner's limit covers them all.
2. Carry each market's exposure into the new run as fixed exposure on its side:
   - per (condition id, side), the cost of every `fill` record, assumed fills included;
   - every `placed` key with no terminal `cancel` or `order` record, counted as filled in full.
3. Count markets that are not in the new config as a constant term.
4. `Session.worst_case` adds this carried amount. `check_caps` and the planning check then use the remaining room.
5. Refuse to start when the carried amount plus the planned minimum quotes passes 30, and print the numbers.

Also:

- Add a selftest with two runs into the same `OUT_DIR`: the second run's order is refused because of the first
  run's fills.
- Add one line to the guide: the cap covers all live runs of the measurement together.

If the owner wants a separate budget per run, that has to be the owner's decision, written down. It cannot be the
program's silent default.

### Minor

**R2. At the shutdown, a timed-out post that is listed late is written off as filled after one read, then stays
live after exit with no warning. (`reconcile` lines 980-994 with `final=True`, `shutdown` lines 1273-1287.)**

What happens:

1. In the final reconcile, one open-orders read without the order sets `absent=True`, so `q.live` becomes False.
2. `close_quotes` then has nothing left, and the retry loop ends after the first attempt.
3. If the exchange lists the order later, nothing reads open orders again.
4. The "NOT confirmed closed ... check open orders on polymarket.com" line covers only live quotes, so it is not
   printed.
5. The session end prints a position that may not exist.

Scenario: a post times out at the first cycle, and open orders list an order only 120 s after it was stored. With
`--max-minutes 1`, the run exits with rc 0 and the order is still live on the fake exchange, 780 s before its GTD
end. The output says "post-error order not in open orders: counted as fully filled" and nothing else.

The cap holds, because the order counts in full. But the program leaves an order alive after it stops and does not
tell the operator. This is the remainder of N2, and the builder chose it ("в конце запуска хватает одного чтения").

Fix: in the shutdown, keep such a quote in `left`. Count it as filled for the records, but treat it as possibly
live. Then the retries read open orders again, and the end line names it with its GTD time.

**R3. A stop signal during `env.post` leaves the quote in status `planned`. (`place` lines 852-869.)**

The quote is added to `m.quotes` before the post, with status `planned`. Ctrl+C, SIGTERM and SIGHUP raise
`KeyboardInterrupt` from the handler, and the exception can arrive while the POST is in flight. Then the quote stays
`planned`:

- It is not `live`, so it counts 0 in the worst case and the resting caps.
- It is not `post-error`, so `reconcile` does not look for it as ours.

At the shutdown, it is cancelled only if the final open-orders read lists it as a stray.

Scenario with the fake exchange storing the order and then raising `KeyboardInterrupt`:

- Listing without delay: it is cancelled as a stray.
- Listing delayed 120 s: rc 130, the session worst case reads 0.00, and 1 order is still live after exit, with no
  warning.

No new order follows, so the cap is not passed. The order was checked before signing. The problem is an order alive
after the stop, and accounting that reads 0.

Fix: set `q.status = "post-error"` (unknown outcome) before calling `env.post`, and set posted or rejected on the
answer. Every interrupted post is then counted, looked for and reported, as in R2.

**R4. Selftest gaps that the mutations show.** None of these mutations opens a cap at the last check before signing.
Each one weakens a second guard, or a fix, without a test noticing:

- Planning check with `max(Yes, No)` replaced by `min(Yes, No)`, and planning check against `worst + wm/2`: both
  survive. Every planning case has symmetric prices (mid 0.50), and the 47-size case is far over 30.
  - Add the guide's own example: market A at mid 0.50, size 20, plus market B at mid 0.30, size 30. That is 9.60 +
    20.40 = 30.00 accepted.
  - Add a case at 30.01 that is refused only because the No side is the larger one.
- `ABSENT_GAP_S = 0` survives. The N2 test does not pin the 30 s spacing. Add a case where the order is listed 35-45
  s late, so that three reads 10 s apart would write it off and three reads 30 s apart would not.
- The loss refusal in `check_caps` with the `begin_stop` call removed from `place` survives. `check_marks` stops the
  run in the same cycle, so the effect is nil, but the claim "place() begins the stop" is untested.
- SIGINT removed from the SIGTERM/SIGHUP handler's ignore list survives. It is redundant with `ignore_sigint()` in
  `shutdown`.
  - Related nit: after the first Ctrl+C, the `except KeyboardInterrupt` branch calls `begin_stop`, which writes a
    record, before `shutdown` ignores SIGINT. A second Ctrl+C in that window of milliseconds still escapes. Call
    `ignore_sigint()` first.
- The final reconcile that never writes off (always waiting for 3 reads) survives. It is safer, not weaker; see R2.

### Disclosed limits, accepted

- Open orders that this run did not place are not counted in the worst case while they live. The live start
  refuses when open orders exist, the locks allow one runner, and such orders are cancelled within 60 s. R3 is the
  one path by which the program's own order joins this group.
- When the midpoint moves after the start, a quote can stop fitting under the cap and its side stays unquoted. That
  is safe, and it is said in the record.
- The `createdAt` GET has never been sent to the real server. It feeds the records only, and a failure gives
  "unknown".

### Required changes 1-6, checked against the code

| # | Item | Status | Evidence |
| - | - | - | - |
| 1 | `MAX_WORST_CASE_LOSS = 30`, a constant | **Holds within one run; across runs see R1** | Line 82. No flag or config key reaches it (unknown keys are refused, argparse has no such flag). Per side: `Mkt.side_exposure` (live = full notional, closed = filled cost, absent = full notional). Per market: max of the sides, `Mkt.worst_case`. Session: sum over all markets, retired included, `Session.worst_case`. Every order: `check_caps` line 777 inside `place`, before `env.sign`. Planning: `_cmd_run` line 1382 refuses the market and prints and records the numbers; with no market left, the run is refused. Skip record with `worst-case cap` and the numbers. Unknown states count as resting and as filled. |
| 2 | 60 / 60 / 20 | **Done** | Lines 80, 81, 83. All three are in `check_caps`; the loss stop is also checked every cycle in `check_marks`. Mutations 150 / 100 / 30, check removed, and `tr` without the new order: all killed (builder's harness and mine). |
| 3 | N1-N6 | **Done** (test gaps in R4) | See the table below. |
| 4 | Records and report | **Done** | `first-quote` with `created_at` and `age_h`. The `book` record has `adj_spread`, `band`, `own_score` and `others_score`, plus `in_band`. The report prints per market and day: min, quoted, band2/1/0, placed, fills, fill cost, estimate, `cred.nat` (`--live` only), age, and a fills line with side, shares and price. Not run against the live earnings endpoint. |
| 5 | Guide | **Done** | Caps table updated. Plain-language section with the two-market example; I recomputed its numbers (9.60, 20.40, 30.00, 21.30, 30.90, 7.50) and they are right. "Как выбираются рынки" is there. Missing: the cross-run statement, see R1. |
| 6 | Selftest and version | **Done, gaps in R4** | 140 checks, ALL PASS. There is a two-market run-time refusal case (32.40 > 30). `VERSION = "1.1"` is printed and recorded. |

### N1-N6, checked against the current code

| # | Status | Evidence |
| - | - | - |
| N1 | **Fixed** | Line 1015: the retired branch runs `reconcile(m)` before `close_quotes`. An adopted order is cancelled in the same cycle. |
| N2 | **Fixed** (gap pin and shutdown remainder: R2, R4) | Lines 980-985: 3 reads, at least 30 s apart, before a write-off. Strays are cancelled whenever seen, with reads at least every 60 s (line 957). The mutation `STRAY_EVERY_S = 100000` is killed. |
| N3 | **Fixed** | Lines 782-784: the loss check is in `check_caps`. The boundary mutation `>=` to `>` is killed. |
| N4 | **Fixed** (nit in R4) | `ignore_sigint()` at the start of `shutdown` (line 1270). The handler also ignores SIGINT. `restore()` puts SIGINT back. |
| N5 | **Fixed** | Three new cases. The builder's harness kills all three mutations. |
| N6 | **Fixed** | Guide lines 79 and 140 are corrected in place. `stray_seen` gives one record per order and outcome. |

### Exposure paths walked

| Path | Cap holds? | Why |
| - | - | - |
| New order | Yes | `check_caps` with the order on its side, before signing. The signed amount is guarded at <= the planned notional. |
| Re-quote, old order not confirmed cancelled | Yes | `close_quotes` returns it in `left`, and the side is skipped (line 1130). The old order stays live, at full notional. Mutation K (place without confirmation) is killed. |
| Partial fill, then re-quote | Yes | `note_fill` sets `filled[side]`, so the side is never quoted again. The remainder is cancelled and counts in full until it is confirmed closed. |
| Placement timed out | Yes | `post-error`: live, counted in full. Re-quote is blocked while its id is unknown (no id means it cannot be cancelled, so it stays in `left`). Written off as filled in full after 3 reads. At the shutdown: R2. |
| Cancel not confirmed | Yes | The quote stays live, counted in full. Six shutdown attempts, then "NOT confirmed closed". |
| Two markets filling in the same cycle | Yes | Fills never raise the worst case: live notional becomes filled cost <= notional. |
| Stop signal during the post | Cap yes, accounting no | R3. |
| Restart within the same records | **No** | R1. |

### What I ran

- **Selftest** `cd pilot && .venv/bin/python -I exp_rewards.py selftest`: **140 checks, ALL PASS**, 3.7 s.
- **Dry run on the shipped example config:** refused, "condition_id is a placeholder", rc 2.
- **Dry run with valid-format ids** (scratch config, proxy 127.0.0.1:9, no key file):
  - It signed with a throwaway key.
  - The geoblock check failed and was only reported.
  - Each market was refused as "check failed (TransportError)", then "no market passed the checks", rc 2.
  - Nothing authenticated was sent.
  - The `.dryrun.jsonl` it wrote held only `market-check` lines (condition ids, no key, no address). I deleted it.
- **My own mutations** (19, on copies; the builder's 19 are separate):
  - Killed (13): new order not counted; this market's exposure ignored; post-error without an id not counted as
    resting; absent not counted as filled; loss check `>`; worst case `>=`; total resting without the new order;
    strays read rarely; re-quote without a confirmed close; partial fill does not block the side; filled cap
    without resting; market cap without the new order; closed quote counted at 0.
  - Survived (6): listed in R4.
- **Scenarios** (copy plus `FakeEnv`):
  - R1: three restarts, 86.40 Yes cost.
  - R2: late listing at the shutdown, 1 order live after exit.
  - R3: `KeyboardInterrupt` during the post, 0 or 1 order live after exit, depending on the listing delay.
- **Static checks:**
  - No home path and no 40-hex address in the program, the guide or the config.
  - `env.post` has one call site (line 861), and it is reached only through `place`.
  - Signing is hard-wired to a post-only BUY with an expiration.
  - `--live` is the only way to a live client.
  - The key, the wallet and the signer are registered as secrets, and records go through `scrub`.
  - `exp_bids.py`, `exp_fav.py`, `exp_release.py` and `smoke.py` have modification times before tonight's rework.
    `live/` and `latency/` have no file newer than this review's previous version.
- **Not tested:** anything against the real exchange or Gamma. That includes `createdAt`, the earnings endpoints and
  how fast the exchange lists a stored order, which is what R2 depends on.

## Fourth review (rework after R1-R4, version 1.2)

Reviewer: Claude, a fresh context. I did not write the program and I did not do the earlier reviews or edits.

Scope:

- `pilot/exp_rewards.py`, version 1.2, 3,083 lines.
- `pilot/EXP-REWARDS.md`, including "Третий ответ".
- The example config.
- The builder's notes on this rework.

How I worked:

- Read in full: `Quote`, `Mkt`, `carried_exposure`, `carried_worst`, `Session` (`__init__`, `worst_case`,
  `check_caps`, `place`, `close_quotes`, `reconcile`, `write_off`, `cycle_market`, `check_marks`, `shutdown`),
  `_cmd_run`, the signal handling, and the selftest cases R1-R4.
- Changed no file except this one.
- Ran mutations and scenarios on copies in a scratch folder, with copies of `smoke.py` and `exp_bids.py` next to
  them, using the file's own `FakeEnv`.
- Sent no request to Polymarket.

### Verdict: PASS

There is no blocker and no major finding. There are 2 minor findings (F1, F2) and 2 nits (F3, F4).

### Earlier findings, checked against the current code

| # | Status | Evidence |
| - | - | - |
| R1 (major) | **Fixed** | See below. |
| R2 | **Fixed** | See below. |
| R3 | **Fixed** | See below. |
| R4 | **Fixed** | See below. |

**R1 evidence.**

- At a live start, `_cmd_run` (lines 1441-1453) calls `carried_exposure()` (lines 616-654) on every live
  `exp-rewards-*.jsonl` file. `.dryrun.jsonl` files and dry-run lines are skipped.
- Per (condition id, side), it counts:
  - every `fill` cost, assumed fills included;
  - plus, for every `placed` key that has no terminal record, the rest of its notional, so that key counts at its
    full notional.
- Terminal records are: `order` rejected, `cancel` with `closed: true`, an assumed fill, or a fill whose total
  reached the size.
- The carried amount is used in three places:
  - in `Mkt.side_exposure`, for the markets in the config;
  - as `carried_other`, for markets not in the config or refused at planning;
  - in the planning `wm`, which adds only the increase over the market's carried maximum.
- The start is refused at a carried amount of 30 or more. A consistency guard (line 1519) compares the session's
  worst case at start with the carried total.

I checked the bound: the carried amount is never lower than what the earlier run held in memory. A live quote at
exit has no terminal record, so it counts in full. A closed quote counts at its fill cost. A quote closed by the
exchange without a `cancel` record counts in full (F3).

**R2 evidence.**

- `reconcile(final=True)` never writes off (line 1044).
- `close_quotes` keeps a post-error quote without an id in `left`, so all 6 shutdown attempts read open orders again.
- After the last attempt, `write_off(..., maybe_live=True)` runs (lines 1350-1354).
- The order is then named with its GTD time in the "NOT confirmed closed" lines and in `still_live`.

**R3 evidence.**

- `q.status = "post-error"` is set before `env.post` (line 919).
- A `KeyboardInterrupt` during the POST leaves the quote counted at 9.60, looked for in open orders, and named in the
  session end.

**R4 evidence.** These cases were added:

- the guide's 30.00 example;
- 30.48, which is over the cap only because of the No side;
- an order listed 40 s late, which pins `ABSENT_GAP_S`;
- `place()` begins the loss stop itself;
- the handler ignores SIGINT;
- `ignore_sigint()` is called first in the `except KeyboardInterrupt` branch.

All six earlier survivors are now killed (see "What I ran").

### Required change 1 and the three lowered caps

- `MAX_WORST_CASE_LOSS = 30` (line 82), `MAX_TOTAL_RESTING = 60`, `MAX_SESSION_FILLED = 60` and `LOSS_STOP = 20`
  (lines 80, 81, 83) are module constants.
- No config key reaches them: `CONFIG_KEYS` refuses unknown keys. No flag reaches them either: argparse has only
  `--config`, `--live` and `--max-minutes`.
- All four are checked in `check_caps` (lines 809-844). It runs inside `place` before `env.sign`, and only the
  geoblock check sits between them. `env.post` has one call site (line 921).
- Each cap has a selftest case that fails when the check is removed or the constant is raised. These mutations are
  killed: 31, check removed, 150, 100, 30.

### Exposure paths walked

| Path | Cap holds? | Why |
| - | - | - |
| New order | Yes | `check_caps` with the order on its side and the carried amount, before signing. |
| Re-quote, old order not confirmed cancelled | Yes | `close_quotes` returns it in `left` and the side is skipped (line 1194). The old order counts in full. |
| Partial fill, then re-quote | Yes | `filled[side]` blocks the side for the rest of the run. A later run may quote it again, with the fill carried on that side. |
| Placement timed out | Yes | `post-error` counts in full until it is found. If it is not found, it is written off as filled in full. A later run carries it in full. |
| Cancel not confirmed | Yes | Live, so it counts in full. Named at exit. A later run carries it in full (no `closed: true`). See F2 for the test gap. |
| Two markets filling in the same cycle | Yes | A fill turns live notional into a cost that is not larger. Only placements raise the worst case, and every placement is checked. |
| Stop signal during the post | Yes | R3. |
| Restart within the same records | Yes | R1. The selftest runs a second live run into the same folder and refuses its re-quote at 30.30. A start with 28.80 carried is refused. A market not in the config counts as a constant term. |
| Earlier run's order still resting at the restart | Yes | Listed: the live start refuses. Not listed yet, or in another market: carried in full, and cancelled as a stray when seen. |
| Ctrl+C, then SIGTERM or SIGHUP during the cancels | Cap yes, orders no | F1. |

### Minor

**F1. If Ctrl+C comes first, a SIGTERM or SIGHUP during the shutdown escapes. Orders stay live after exit with no
warning. (`_cmd_run` lines 1525-1533, `shutdown` line 1334, `install_stop_signals` lines 1541-1564.)**

How it happens:

1. Ctrl+C raises `KeyboardInterrupt` through Python's default SIGINT handler, not through the program's handler. So
   the SIGTERM and SIGHUP handlers stay armed.
2. `ignore_sigint()` covers SIGINT only.
3. A SIGHUP or SIGTERM during the shutdown in the `except KeyboardInterrupt` branch raises a new `KeyboardInterrupt`.
   Nothing catches it.
4. The same happens to a first SIGTERM or SIGHUP during the shutdown in the `except BaseException` branch.

A plausible way to hit it: the operator presses Ctrl+C and then closes the terminal window while "stop retry" runs.

Scratch scenario, a copy with `FakeEnv`: two orders posted, then `KeyboardInterrupt` in the loop, then a SIGHUP (or
a SIGTERM) sent to the process at the first cancel call. The result for each signal:

- `KeyboardInterrupt` escapes from `cmd_run`.
- 2 orders are live after exit.
- No `session-end` record is written.
- No "NOT confirmed closed" line is printed.

The cap holds:

- Both orders were checked and count in full.
- A later run refuses to start while they are listed, and otherwise carries them in full.
- They die by GTD within 15 minutes.

But the program leaves orders alive after it stops. This contradicts the handler's docstring ("further ones are
ignored so they cannot cut the shutdown short"). It also contradicts guide line 372 ("как уже было с SIGTERM и
SIGHUP"), which holds only when SIGTERM or SIGHUP comes first.

Fix: at the start of `shutdown`, and first in both `except` branches, ignore SIGINT, SIGTERM and SIGHUP together.
For example, make `ignore_sigint()` ignore all three; `restore()` already puts back all three. Then add a selftest
case "Ctrl+C, then SIGHUP during the cancels: no live order after exit".

**F2. A test gap in the cross-run count: a `cancel` record without `closed: true` is never tested as non-terminal.
(`carried_exposure` line 644.)**

- The mutation `elif t == "cancel":`, which treats any cancel record as terminal, survives the selftest.
- With that mutation, an order whose cancel was not confirmed and which was still live at exit would be carried at
  its fills only, usually 0, instead of its full notional.
- The code is right today. The test does not pin it.

Fix: add a line to the R1 record test: `placed` k5 for 10, then `cancel` k5 with `closed: false`, carried 10.

### Nits

**F3.** A quote that the exchange closes without a `cancel` record is carried in full by later runs. This happens
when `refresh_state` in step 1 of the cycle reads it as closed: GTD expiry, or a cancel by the exchange. This is
conservative and can only shrink the room a later run gets. If it eats the room in practice, write an `order` record
with `closed` when step 1 sees a quote close.

**F4.** "Второй ответ" (guide line 367) still says one read is enough at the end of a run. It is history and R2
replaced it, but a reader could take it as current. A short "(заменено третьим ответом)" would help.

### The builder's disclosed limits, accepted

- The loss stop (20) and the filled cap (60) count one run only. Across runs, the loss is bounded by the
  worst-case cap.
  - The filled cap also holds across runs: each market's Yes plus No is at most twice its worst case, so the sum
    over markets is at most 60.
  - The loss stop is blind to carried positions. That is acceptable only because the cap is what holds the loss.
- Dry runs carry nothing. They send no orders.
- An assumed fill written at the stop (`maybe_live`) stays in the records as filled in full, even if it later turns
  out unfilled. This is conservative.
- No test against the real exchange. Nothing here changes that.

### What I ran

- **Selftest** `cd pilot && .venv/bin/python -I exp_rewards.py selftest`: **154 checks; ALL PASS**, 4.1 s.
- **Dry run on the shipped example config** (`run --config experiments/rewards/rewards-example.json`): refused,
  "condition_id is a placeholder", rc 2. Nothing was written to `out/` except the existing log.
- **Dry run with valid-format ids**, on an unchanged copy in the scratch folder:
  - The proxy was cut and there was no key file.
  - It signed with a throwaway key, and the geoblock check was only reported.
  - Both markets were refused as "check failed (TransportError)", then "no market passed the checks", rc 2.
  - The record held only `market-check` lines, with no key and no address.
- **Mutations** (28, each on its own copy, with the full selftest):
  - Killed (25):
    - carry dropped from `side_exposure`;
    - `carried_other` dropped;
    - planning start at 0 instead of the carried amount;
    - non-terminal keys not carried;
    - any `order` record terminal;
    - any fill terminal;
    - only one experiment's files read;
    - R3 status line removed;
    - final reconcile writes off;
    - `maybe_live` not named;
    - shutdown write-off removed;
    - `close_quotes` drops a quote without an id;
    - handler SIGINT ignore removed;
    - `except` branch `ignore_sigint` removed;
    - `place()` loss stop not begun;
    - planning `min` instead of `max`;
    - planning `wm/2`;
    - `ABSENT_GAP_S = 0`;
    - worst-case cap 31;
    - worst-case check removed;
    - resting cap 150;
    - filled cap 100;
    - loss stop 30;
    - live quote at its fill cost;
    - retired markets left out of the sum.
  - Survived (3):
    - `cancel` without `closed` treated as terminal: F2.
    - Planning `wm` without the carry. This is stricter, not weaker: `max(cy+Y, cn+N) - max(cy, cn) <= max(Y, N)`.
    - The start refusal at carried >= 30 removed. This is redundant: `wm > 0` for every market, so the planning check
      refuses every market and the run stops with "no market passed".
- **Scenario F1:** Ctrl+C, then SIGHUP, and separately SIGTERM, at the first cancel. Both escaped, with 2 orders live
  after exit and no `session-end` record.
- **Static checks:**
  - No home path and no run of 40 or more hex characters in the program, the guide or the config.
  - `env.post` has one call site.
  - `exp_bids.py`, `exp_fav.py`, `exp_release.py` and `smoke.py` were not modified tonight. Their latest
    modification is 2026-11-30 12:36 UTC.
  - `live/` and `latency/` have no file newer than this review file's previous version.

## Fifth review (version 1.3)

Reviewer: Claude, a fresh context. I did not write the program and I did not do the earlier reviews or edits.

Date: 2026-12-01, 05:24-05:33 UTC (by `date -u`).

Scope:

- The difference `fa291da` -> working tree for `pilot/exp_rewards.py` (version 1.3, 3,200 lines) and
  `pilot/EXP-REWARDS.md`, read line by line.
- The builder's report on F1-F4.

How I worked:

- I read in full the code the change touches: `carried_exposure`, `cycle_market`, `refresh_state`, `close_quotes`,
  `reconcile`, `write_off`, `run`, `begin_stop`, `shutdown`, `_cmd_run`, `install_stop_signals`,
  `ignore_stop_signals`, and `exp_bids.order_closed`.
- I ran reverts and scenarios on copies in a scratch folder, with copies of `smoke.py`, `exp_bids.py` and the example
  config next to them.
- I changed no file except this one.
- I sent no request to Polymarket.

**State of the tree.** `git status` is clean. The v1.3 changes to the two files are already committed, in `65888d0`
("R4-01 accepted ..."), which went in before this review. That commit's other files are R4-01 study files and the
HANDOFF. For this work, no file outside `pilot/exp_rewards.py` and `pilot/EXP-REWARDS.md` changed since `fa291da`.
These files are unchanged since `fa291da`: `exp_bids.py`, `exp_fav.py`, `exp_release.py`, `smoke.py`, `live/` and
`latency/`. The added lines contain no home path and no run of 40 or more hex characters.

### Verdict: PASS

There is no blocker and no major finding. There are 3 minor findings (G1-G3) and 1 nit (G4).

### Fourth-review findings, checked against the code

| # | Status | Evidence |
| - | - | - |
| F1 | **Closed** | `ignore_stop_signals()` (line 1574) sets SIGINT, SIGTERM and SIGHUP to SIG_IGN. It is called first in `shutdown` (line 1340) and first in both except branches (lines 1532, 1537). `restore()` puts all three back. The 3 new cases pass. The SIGINT-only revert fails all 3, and the revert without the call in the error branch fails the error case. |
| F2 | **Closed** | The k5 lines (placed 10 on No, posted, then a cancel with `closed: false`) are carried at 10. The revert `elif t == "cancel":` fails F2 and the F3 record case. |
| F3 | **Closed** | Step 1 writes `order` / `closed-by-exchange` / `closed: true` only when `q.closed` is set. `q.closed` comes only from `order_closed()`: MATCHED, INVALID, EXPIRED or CANCELED*, and anything unknown counts as live. Line 644 treats that record as terminal. Removing the record write fails the run-level case. Removing the terminal condition fails both F3 cases. My own revert, which writes the record for every refreshed quote, also fails the run-level case. |
| F4 | **Closed** | A line under the "Второй ответ" heading and the parenthesis in the N2 bullet say that R2 replaced the part about the end-of-run read. "Четвёртый ответ" is added. The selftest count of 160 matches. |

The builder listed four reverts. I reproduced all four, with the full selftest each time. Each FAILs exactly the
cases the builder named.

### The shutdown under every signal order

I ran 18 scenarios on a copy of the selftest (copy only), using `FakeEnv` with two orders posted. Each scenario sends
the first event at T0+100 and then one signal at each successive `cancel` call.

- When every cancel is confirmed, there is only one `cancel` call, so only the first signal in the list arrives.
- The second batch therefore uses a fake cancel that never confirms. All 6 shutdown attempts then run, and every
  listed signal really arrives during the cancels.
- "All three at once" acts as SIGINT first: the `KeyboardInterrupt` is raised right after the first `os.kill`.

Batch with unconfirmed cancels (NC), where every signal is delivered during the cancels:

| First event | Signals during the cancels | v1.3 | v1.2 (`fa291da`) |
| - | - | - | - |
| STOP file | SIGINT, SIGTERM, SIGHUP | rc 0, 2 named in `still_live` | rc 130, 2 named (shutdown re-run) |
| SIGTERM | SIGINT, SIGHUP, SIGTERM | rc 130, 2 named | rc 130, 2 named |
| SIGHUP | SIGTERM, SIGINT, SIGHUP | rc 130, 2 named | rc 130, 2 named |
| SIGINT | SIGHUP, SIGTERM, SIGINT | rc 130, 2 named | **KeyboardInterrupt escaped, no session end** |
| all three | SIGINT, SIGTERM, SIGHUP | rc 130, 2 named | **escaped** |
| RuntimeError in the loop | SIGTERM, SIGHUP, SIGINT | re-raised, 2 named | **escaped** |
| BaseException in the loop | SIGINT, SIGTERM, SIGHUP | re-raised, 2 named | **escaped** |

Batch with confirmed cancels:

| First event | Signal at the cancel | v1.3 | v1.2 |
| - | - | - | - |
| STOP file | SIGHUP, or SIGTERM | rc 0, 0 live | rc 130, 0 live |
| SIGTERM / SIGHUP / SIGINT / all three | the first in the list | rc 130, 0 live | rc 130, 0 live |
| RuntimeError | SIGINT | re-raised, 0 live | re-raised, 0 live |
| RuntimeError | SIGTERM | re-raised, 0 live | **escaped, 2 live** |
| BaseException | SIGHUP | re-raised, 0 live | **escaped, 2 live** |

In every v1.3 row:

- there is exactly one `session-end` record;
- the SIGINT, SIGTERM and SIGHUP handlers are what they were before;
- every order is either cancelled with confirmation, or named in `still_live` and in the "NOT confirmed closed" lines
  with its GTD time;
- a named order is carried by `carried_exposure` at its full notional (9.60 + 9.60).

Two more paths, by reading the code:

- **A signal during a normal-end shutdown, before its first line.** The `KeyboardInterrupt` comes out of
  `s.run()`. The `except KeyboardInterrupt` branch runs `shutdown` again, so the cancels are done.
- **A signal during the `finally`.** After `restore()`, the shutdown is already over.

### Worst-case accounting after F3

The bound I checked: a later run carries at least what the earlier run held in memory. It holds.

- **The record and the run's own memory.** The record is written only where the run itself starts counting the
  quote at `matched * price` (`filled_cost` of a closed quote).
- **The fill record comes first.** `note_fill` writes the fill record, with fsync, before the closed record. If that
  write fails, `refresh_state` raises, step 1 skips the quote with `continue`, and no closed record is written. The
  key stays non-terminal and is carried in full.
- **One record per quote.** Step 1 refreshes only live quotes, so the record is written once.
- **Dry runs.** Dry-run records are skipped. Step 1 does not run in a dry run.
- **No other `order` record carries `closed`.** Earlier record files (v1.1, v1.2) never wrote it. Nothing else
  reads `order` records by status: `report` does not, and `day_placements` counts `placed` records.
- **Statuses that are not exact.** A status spelled differently, such as `ORDER_STATUS_MATCHED`, counts as live,
  which is conservative.

For EXPIRED, INVALID and CANCELED*, nothing can still rest, and `size_matched` is final. So the carry is never less
than the truth. MATCHED is the one exception, as G3 explains.

### Minor

**G1. A first Ctrl+C still leaves a window of a few microseconds for SIGTERM or SIGHUP (`install_stop_signals`
line 1548, `_cmd_run` line 1532).**

How it happens:

1. Ctrl+C raises `KeyboardInterrupt` through Python's `default_int_handler`. That handler does not ignore anything.
2. Signals that arrive while the exception unwinds raise another `KeyboardInterrupt`, which is still caught by the
   except branch.
3. A SIGTERM or SIGHUP that arrives after `except KeyboardInterrupt:` has matched, but before
   `ignore_stop_signals()` has reached SIGTERM, raises a new `KeyboardInterrupt` out of the except branch. That
   stretch covers the two imports, the thread check and the SIGINT line.
4. The escaped exception skips the shutdown. Orders then stay until their GTD end, at most 15 minutes. The cap still
   holds.

The builder calls this window "not closable in pure Python". It can be closed:

- In `install_stop_signals`, install the same `handler` for SIGINT as well. `old` already saves SIGINT, and
  `restore()` already restores it.
- The first signal of any kind then sets all three to SIG_IGN before it raises.
- A signal that is already pending when its Python handler has become SIG_IGN is skipped by CPython.

The likelihood is very low, so this is minor.

**G2. The guide does not say what to do if the stop hangs (guide line 150, the stop table).**

- Since v1.3, `kill` and closing the terminal do nothing during the cancels, just like a second Ctrl+C.
- If exchange calls stop answering during the stop, only `kill -9` ends the program. The program does not set
  timeouts on the SDK calls; I did not check the SDK defaults.
- The table says only "повторный Ctrl+C не действует".

Fix: add one line to the table. Say that during the stop, `kill` and closing the window do nothing either. Say that
if `session ... done` has not appeared after a few minutes, the operator should use `kill -9` and then check open
orders on polymarket.com; the orders die by GTD within 15 minutes.

**G3. For MATCHED, the F3 record trusts `size_matched` (`cycle_market` lines 1092-1095, `carried_exposure`
line 644).**

- MATCHED means filled in full.
- If the exchange ever reported MATCHED while `size_matched` was still below the size, a later run would carry only
  `size_matched * price`. That is less than the truth, which is the full notional.
- Before F3, the later run carried the full notional in this case.
- The run itself already trusted the same reading, so this is not a new weakness inside one run. The F3 change
  extends it across runs.

Fix: carry a MATCHED quote at its full notional. One way is to write `matched = size` in the record and add a fill
record for the difference. Another is not to treat a closed record whose state is MATCHED as terminal, in which case
a fill whose total reached the size is still terminal. Real reports probably have `size_matched` equal to the size at
MATCHED, so this is minor.

### Nit

**G4. No test pins the `ignore_stop_signals()` call at the start of `Session.shutdown()` (line 1340).**

- Removing the call passes 160/160.
- The behaviour stays safe without it. In my STOP-file scenario on that revert, the signal raises
  `KeyboardInterrupt` inside the normal shutdown, the except branch runs the shutdown again, and every order is
  cancelled. Only the exit code changes, from 0 to 130.
- Fix: add a case "STOP file, then SIGHUP during the cancels: rc 0, nothing live".

### Pre-existing, not counted

- An exception raised inside `shutdown` itself, for example an `OSError` from `rec()` on a full disk, ends the
  cancels and nothing names the remaining orders.
- This is unchanged since v1.0 and not part of F1-F4. The orders are still carried in full by a later run and die by
  GTD.

### What I ran

- **Selftest** `cd pilot && .venv/bin/python -I exp_rewards.py selftest`: **160 checks; ALL PASS**, 3.9 s.
- **Cap constants.** The diff touches none of the `MAX_*`, `LOSS_STOP`, `ABSENT_*`, `CANCEL_RETRIES` or `STRAY_*`
  lines. The values are unchanged: 30 / 55 / 60 / 60 / 30 / 20.
- **Reverts** (8, each on its own copy, with the full selftest each time):

  | Revert | Result |
  | - | - |
  | `ignore_stop_signals` ignores SIGINT only | 3 F1 cases FAIL |
  | no ignore call in the except-BaseException branch | the error-branch F1 case FAILs |
  | `elif t == "cancel":` | F2 and the F3 record case FAIL |
  | no closed-by-exchange record | the F3 run-level case FAILs |
  | no `closed is True` terminal condition | both F3 cases FAIL |
  | closed record written for every refreshed quote | the F3 run-level case FAILs |
  | no ignore call in the except-KeyboardInterrupt branch | the R4 nit case FAILs |
  | no ignore call at the start of `shutdown` | all pass (G4) |

- **Signal-order scenarios** (18 in two batches of 9, on copies):
  - v1.3 passes 169/169 (160 + 9) in both batches.
  - `fa291da` FAILs 2 in the first batch and 5 in the second, all as F1 predicted.
  - The first batch also passes on the G4 revert.
- **Network.** None.

## Sixth review (version 1.4)

Reviewed: `git diff 8f87017 -- pilot/exp_rewards.py pilot/EXP-REWARDS.md` against the working files, line by line
(2026-12-01, 05:36-05:45 UTC). I read the code at the working tree; HANDOFF and the builder's report were not used as
evidence.

### Verdict: PASS

No blocker, no major. Minor H1, H2; nit H3.

### Fifth-review findings, checked against the code

| Finding | Change | Test | Revert on a copy |
| - | - | - | - |
| G1 | `install_stop_signals` installs `handler` for `sigs + [signal.SIGINT]`; `old` and `restore()` already covered SIGINT | "G1: first Ctrl+C ..." | loop back to `for sg in sigs:`: 163 checks, only G1 FAILs (SIGINT=default_int_handler, SIGTERM=handler) |
| G2 | stop-table row: during the cancels `kill` and closing the window do nothing; if `session ... done` does not appear after a few minutes, `kill -9` and check open orders on polymarket.com; GTD within 15 minutes kept | documentation | - |
| G3 | `carried_exposure`: an `order` record with `closed: true` is terminal only when its normalised state is not MATCHED | "G3: Yes quote (notional 9.60) reported MATCHED with matched 5 of 20 ..." | condition back to `r.get("closed") is True`: only G3 FAILs (carried 2.40) |
| G4 | none (test only) | "G4: STOP file, then SIGHUP during the cancels ..." | `ignore_stop_signals()` at the start of `shutdown()` replaced by `pass`: only G4 FAILs (rc 130) |

All four are closed. The guide's "Пятый ответ" section matches the code, except that its G3 sentence ("переносит
полностью") is wider than the fix (see H2).

### Ctrl+C in every phase (version 1.4)

- **Before the handlers are installed** (config, market checks, balance): Python's default handler. The
  `KeyboardInterrupt` leaves `_cmd_run`; nothing has been posted (orders are posted only in `s.run()`); `restore` is
  not bound, nothing to restore; the process exits with Python's own 130. Unchanged since 1.0.
- **Inside `install_stop_signals`, after SIGINT is installed and before it returns** (microseconds): the handler
  raises out of the call, `restore` is not bound, so the three handlers stay ignored. No order exists yet and the CLI
  process exits. Same shape as 1.3 for SIGTERM; not counted.
- **In `s.run()` before the first order, during a POST, during the loop sleep**: `handler` sets SIGINT, SIGTERM and
  SIGHUP to SIG_IGN, prints, raises; `except KeyboardInterrupt` -> `ignore_stop_signals()` (now redundant) ->
  `begin_stop` -> `shutdown()` -> rc 130; `finally` -> `restore()`. The POST case keeps the R3 rule (status
  `post-error` before the POST). Covered by N4, R3, both F1 cases and G1.
- **During the shutdown**: reached from the except branch, every signal is already ignored. Reached from the normal
  end of `s.run()`, `shutdown()` ignores all three first (G4 pins it); a signal in the instants before that line
  raises inside the normal shutdown and the except branch runs the full shutdown again (rc 130).
- **Twice in a row**: the second Ctrl+C finds SIGINT ignored and is dropped by CPython.
- **Dry run**: the same `_cmd_run` path; `install_stop_signals` is called for dry runs too, `restore()` in `finally`.
- **Selftest**: `run_cfg` goes through `cmd_run` on the fake exchange, so each run installs and restores. The G1
  case restores in a `finally`. A real Ctrl+C during the selftest touches only fake orders.
- **Exception from the handler itself**: see H1.

I also checked whether closing a terminal makes `print` fail (EIO) in the handler: on a pty whose master was closed,
`print` in the SIGHUP handler and afterwards succeeded on this machine, so that is not a finding.

### What a later run carries for each closing status (version 1.4)

Measured with `carried_exposure` on hand-written records (placed Yes 20 @ 0.48 = 9.60, fill 5 = 2.40):

| Status at close | Record | Carried Yes | Can more be alive or filled? |
| - | - | - | - |
| MATCHED in full (fills 20/20) | `order` closed, MATCHED | 9.60 | no; full notional |
| MATCHED, stale size 5/20 | `order` closed, MATCHED | 9.60 | correct: full notional (G3) |
| MATCHED, stale size 5/20 | `cancel` closed, MATCHED | **2.40** | yes, 7.20 more was filled (H2) |
| `OrderStatus.MATCHED` | `order` closed | 9.60 | normalised like `order_closed` |
| EXPIRED after a partial fill | `order` closed | 2.40 | no; dead by GTD, fills recorded |
| CANCELED (exchange or our cancel) | `cancel` / `order` closed | 2.40 | no |
| INVALID | `order` closed | 2.40 | no |
| unknown or missing status | no closed record (`order_closed` false) / `cancel` closed false | 9.60 | counted live, full notional |

Only the `cancel`-path MATCHED row is below what could be filled. Inside one run the session itself still holds a
MATCHED quote at matched x price; the builder disclosed this and the fifth review accepted it.

### Minor

**H1. An exception from `out()` inside the stop handler replaces `KeyboardInterrupt` (`install_stop_signals`
lines 1560-1565).**

- The handler first sets SIGINT, SIGTERM and SIGHUP to SIG_IGN, then calls `out()`, then raises.
- If `out()` raises (the log file `open`/`write` fails, or a re-entrant write on stdout raises `RuntimeError`), that
  exception leaves the handler instead of `KeyboardInterrupt`.
- The main code spends most of a live run inside `try: ... except Exception` blocks around exchange calls (POST,
  state read, cancel, open orders, clock). There the exception is swallowed as an API error. The loop goes on with all
  three stop signals ignored: Ctrl+C, `kill` and closing the window do nothing; only the STOP file, the end time, the
  API-error stop or `kill -9` end it.
- Shown on a copy with `out` patched to raise `OSError` and SIGINT sent inside an `except Exception` block: 1.4 prints
  "swallowed as API error: OSError" with all three handlers SIG_IGN; the G1 revert (1.3 behaviour for Ctrl+C) reaches
  the except branch with `KeyboardInterrupt`.
- 1.3 already had this for SIGTERM and SIGHUP; G1 extends it to Ctrl+C, the operator's main stop. The trigger needs
  `out()` to fail at that instant, so the likelihood is very low; the caps and GTD still bound the damage. Minor.
- Fix: in `handler`, `try: out(...)` / `except BaseException: pass` before `raise KeyboardInterrupt`, so the handler
  always raises `KeyboardInterrupt`. Test: patch `out` to raise, send SIGINT inside an `except Exception` block, expect
  `KeyboardInterrupt`.

**H2. The G3 rule is not applied to `cancel` records (`carried_exposure` line 648, `close_quotes` lines 995-1000).**

- `close_quotes` writes `cancel` with `closed=q.closed`, `state=q.last_state`, `matched=q.matched`. A cancel that
  races with the fill of the rest of the order ("after fill" or the stop) can read state MATCHED.
- `carried_exposure` treats `cancel` with `closed: true` as terminal whatever the state. With a stale matched size the
  later run carries 2.40 instead of 9.60, the same hole G3 closed for the `order` record.
- Pre-existing since 1.2 and resting on the same improbable premise as G3 (a stale `size_matched` at MATCHED), so
  minor. But the guide's G3 sentence says a MATCHED quote is carried in full, which is true only for the `order` path.
- Fix: one helper for both branches (closed true and normalised state not MATCHED), and a test with a `cancel` record
  closed MATCHED 5/20 -> 9.60.

### Nit

**H3.** The new docstring lines in `carried_exposure` (line 627, 192 characters) and `install_stop_signals`
(line 1552) are longer than the surrounding text. The file already has other long lines; cosmetic.

### Scope and caps

- `git diff 8f87017 -- pilot/exp_rewards.py` touches no `MAX_*`, `LOSS_STOP`, `ABSENT_*`, `STRAY_*`, `CANCEL_*` line;
  values unchanged (30 / 55 / 60 / 60 / 30 / 20 and the rest).
- `git status` at 05:36 UTC: modified `pilot/exp_rewards.py`, `pilot/EXP-REWARDS.md` (the builder) and
  `catalog/pool.json`, `docs/strategy-pool.md` (not the builder, not part of this change; `HANDOFF.md` and the
  workflow file are in the committed `85749d6`). During this review the coordinator committed all four as WIP in
  `936b901`; `git diff 8f87017 936b901 -- pilot/` equals the diff reviewed here (86 + 12 lines), and at 05:41 UTC the
  only working change is this review file.
- No home path, wallet address or key in the two changed files.

### What I ran

- **Selftest** `cd pilot && .venv/bin/python -I exp_rewards.py selftest`: **163 checks; ALL PASS**.
- **Reverts** (3, each on its own copy in my scratch directory with `exp_bids.py`, `smoke.py` and the example config,
  full selftest each): G1, G3, G4 as in the table above; each gives 163 checks, FAILURES, only its own case failing.
- **H1 demonstration**: `install_stop_signals` from 1.4 and from the G1 revert, `out` patched to raise, SIGINT inside
  an `except Exception` block.
- **H2 table**: `carried_exposure` on 8 hand-written record sets.
- **Hung-up terminal**: a pty child with a SIGHUP handler that prints; the master closed; both prints succeeded.
- **Network.** None. No commit, no push.

## Seventh review (version 1.5)

Reviewer: independent, fresh context. I did not write the program, and I edited only this file. Scope: `git diff
65893ef -- pilot/` (`exp_rewards.py` +410/-37, `EXP-REWARDS.md`, the example config), checked against the seven
required changes, addendum 2 of the live rules and V2-SIGNING-CHECK.md. Review time 06:32-06:41 UTC by `date -u`.

### Verdict: NEEDS_WORK

1 major (J1), 3 minor (J2-J4), 2 nits (J5, J6). The money caps hold on every path I walked, restarts included. J1
breaks a wide-book rule that addendum 2 relies on, through a restart the guide itself describes. The fix is small.

### Major

**J1. The wide-book rules are kept in memory only. A restart quotes the market again after a fill, re-enters the
filled side, and loses the rule (c) reference. A second run can also name a different wide-book market.**

- Where the state lives:
  - `wide_fill_retire` and the new block in `check_caps` read `m.filled` and `m.retired`. Both are new for every
    `Session`.
  - `wide_moved` compares with `m.quotes`, which is empty at the start of a run.
  - `MAX_WIDE_MARKETS` is checked only inside one config (`parse_config`).
  - Nothing reads the earlier live records' `fill`, `retire` or `session-start.wide_book_market` for this purpose.
    `carried_exposure` reads only money.
- Shown on a scratch copy (fake exchange, two live runs into one record folder):
  - Run 1: Yes filled 5 of 20, No cancelled with confirmation, retired. Correct.
  - Run 2, 20 minutes later, same config: the market check says `accepted`. It places **Yes 0.48 x 20 and No
    0.48 x 20**. Its records show worst case 12.00 = carried 2.40 + 9.60, exactly at the wide cap.
  - The same with Yes filled in full in run 1: run 2 refuses Yes (19.20 > 12) and places No.
- What still holds: the 12 pUSD (carried exposure is in `m.worst_case`) and the 30 pUSD.
- What breaks:
  - Required change 5(b): "retired for the rest of the session: no further order in it".
  - Addendum 2: "one fill per side, no re-entry on a filled side". In run 2 the Yes side goes from 5 shares to a
    possible 25.
  - Rule (c): "the book it was chosen for is gone". After a restart, moves are measured from the new book, so a
    market retired for a two-band move is quoted again in the moved book.
  - Addendum 2: "at most one market of a session". A restart with a config that names another market as wide-book
    gives the session a second one.
- Why this path is reachable: protocol.md defines one session of up to 48 hours, and a program run is shorter. The
  guide tells the operator to "запустить снова" after a clock refusal (EXP-REWARDS.md, around line 379). Stops by
  API errors, the clock or a crash end a run, not the measurement. The guide's own wording, "до конца запуска"
  (until the end of the run), is accurate for the code, but the required change and the addendum say "session".
- Fix (about 15 lines):
  - At the start of a live run, read the earlier live records of the same experiment `name`.
  - Refuse a `wide_book` market at the market check (record `refused`, both facts named) when those records hold
    for its cid any of: a `fill` (assumed fills included), a `retire`, or a non-zero carried exposure. A simpler
    form refuses on carried exposure > 0 or any `retire` record.
  - Refuse the config when an earlier `session-start` of the same name has `wide_book_market` set to a different
    cid.
  - Selftest: the two-run scenario above. Run 2 must place nothing in the wide market and record the refusal. The
    other-market config must be refused.

### Minor

**J2. After a fill the addendum-2 report items cannot be computed from the program's records.** Addendum 2 asks
the report to give, for market A, what each bought position could be sold for at +5, +30 and +120 minutes. A fill
retires the wide market at once. A retired market only feeds `mark_from_books`, which keeps marks in memory and
writes no record. So after the fill there is no record of either token's best bid. The builder disclosed that the
report lacks these lines, but not that the data is missing too. Fix: for a retired market that holds a position,
write a small `mark` record every `RECORD_EVERY_S`: the best bid of each token without our orders, and the mark. Or
state before the session that the other window's book record supplies these numbers.

**J3. A non-subtracted own order still moves the wide-book midpoint.** This covers a post-error order without an id
(disclosed) and a cancelled order the public book still shows for a moment. In a wide book that order is the best
level by far. On a copy (others 0.37/0.63, mid 0.50 -> 0.52), the book still showed the cancelled own Yes 0.48 for
60 s, and the next cycle read the midpoint as 0.565 and retired the market. Retiring is the safe outcome. When the
others' best level is closer, the shift is under one band, and the program re-quotes once toward its own stale order
(one step, at most one band, at most every 30 s). No money effect beyond that. Fix (optional): subtract every own
quote that is live or was closed in the last cycle, not only `m.current`. At least name the stale-book case next to
the post-error case in the disclosed limits.

**J4. A transient read failure of the book format retires the market for the whole run (disclosed design choice).**
`format_refusal` turns any exception into a refusal, and at the 30-minute re-check that retires the market. One
network blip at a re-check costs market A for the rest of the run, and with J1 fixed it cannot come back in a later
run either. That is the safe direction and follows "cannot be read -> refused" literally. Suggest one retry, after
`CANCEL_RETRY_S`, before refusing at the re-check. The owner may also accept it as is.

### Nits

**J5.** The `wide_fill_retire(m)` call added just before `place` in the re-quote loop
(`if self.stopping or self.wide_fill_retire(m): return`) is untested. Taking it out passes 196/196. It is redundant:
`check_caps` refuses any order after a fill (that revert fails), and the next cycle retires the market. Keep it, and
optionally add a case where the fill becomes known during the other side's re-quote cancel.

**J6.** A re-quote that moves the midpoint by exactly one band can price the new Yes bid at our own still-resting
No's mirror. Yes is re-quoted before No, and `analyze` subtracts our No from the asks. For example, v 0.04, mid
0.50 -> 0.54: Yes 0.52 against our No 0.48. Post-only makes the exchange reject it (counted as a rejection), so
nothing is taken. The same exists for ordinary markets since 1.0.

### Required changes 1-7, checked against the code

| # | Change | Code | Test; revert on my copy |
| - | - | - | - |
| 1 | H1 | `handler`: `out()` inside `try/except BaseException: pass`, then `raise KeyboardInterrupt` | "H1: ..."; 1.4 handler back: only H1 FAILs ("swallowed as API error: OSError") |
| 2 | H2 | `closed_terminal(r)` used for `order` and `cancel` | "H2: ... 9.60" + CANCELED companion 2.40; cancel branch back to `closed is True`: only the 9.60 case FAILs |
| 3 | H3 | both docstrings reflowed; the 192-character line is gone (lines over 120 characters: 31 -> 29, all older) | cosmetic |
| 4 | format guard | `signs_v2` = SDK `is_v2_position_id` (the rule `orders.py:119` uses); `format_refusal` in `plan_market` for both tokens before the `books` split, so at the start and every re-check; v2 / absent / other value / failure / not a book / other token handled as required; both readings named | 7 unit cases + session flip + adapter; guard removed: 6 FAIL |
| 5 | wide book | see the walk below | see below |
| 6 | guide | caps table (2 rows), waiver note, format row, "Рынок с широким стаканом", "Проверка формата заявки", "Шестой ответ" (H1-H3, 196); example config `wide_book: false` x3 | - |
| 7 | version | `VERSION = "1.5"`, one-line note | - |

The format guard against real replies: I ran `format_refusal` with `RealEnv.book_version` on the three raw `/book`
replies saved for V2-SIGNING-CHECK (scratch `vv/net`, read on 2026-12-01). Two v2 books with v2-namespace token ids
were accepted. One CTF book with no `version` and a CTF id was accepted. The raw reply has `asset_id`, `bids` and
`asks`, so the adapter's shape checks fit it. The guard does not refuse every market. A mismatch, an unknown value or
a failed read is refused.

### Wide-book scenarios walked (fake exchange, live mode, others 0.30/0.70 unless noted, band 0.035, min size 20)

Run as extra cases on a scratch copy (`r7/base/exp_rewards_r7.py`). Results:

| Scenario | Result |
| - | - |
| Both own orders resting, 20 min | Yes/No 0.48 at 0 s and the GTD refresh at 660 s; every midpoint 0.50; at most 1 live order per token; never chased |
| Only one own order rests (other side refused by the SDK), each side | builder's case: 1 order in 10 min, midpoint 0.50; Yes or No subtraction removed: FAIL |
| Yes filled in full | No cancel confirmed, retired, no further order |
| Yes filled 5/20 | builder's case: same, 2 orders in 15 min |
| No filled 3/20 while cancels fail | retired; the retired branch keeps cancelling each cycle; no order placed; cancels never confirmed, named at the stop (as before) |
| Yes rejected at the post once | Yes re-posted after 30 s at 0.48; No unaffected; midpoint 0.50 |
| Others' midpoint +1 tick (0.51) | no re-quote until the GTD refresh (requote_ticks 2), then 0.49 / 0.47 |
| +half a band (to 0.515) | Yes left the band, re-quoted 0.48 -> 0.49 at 120 s; No at the refresh 0.46; no retire |
| +two bands (0.57) | retired ("more than one band"), nothing live |
| creeping +0.02 a minute | one re-quote, then retired when the move since the No quote passed one band |
| maker joins inside the band (0.45 x 200, 0.48 x 200 at our price, 0.49 x 200) | midpoint 0.575 / 0.59 / 0.595, retired each time; nothing live |
| maker joins below the minimum size (x 10) | ignored by the adjusted midpoint, no change |
| book one-sided for 3 min | both pulled, back at 300 s at the same prices, no retire |
| restart in the middle | **J1** |

Caps of the wide market: `plan_market` refuses max(Yes, No) above 12 at the quote prices. `check_caps` refuses above
12 before every order, with fills, resting orders and carried exposure, and refuses any order after a fill or a
retire. Reverts: the plan cap, the order cap and the after-fill block each FAIL their case. The 12 sits inside the 30:
`MAX_WORST_CASE_LOSS` is checked first and is unchanged. No wide path skips post-only or `guard_signed`.

### Reverts I ran myself (15, each on its own copy with `exp_bids.py`, `smoke.py` and the example config, full selftest)

| Rule taken out | Result |
| - | - |
| `wide_fill_retire` (returns False) | 196, FAILURES: only "Yes filled 5 of 20" |
| `wide_moved` (returns False) | only "0.50 -> 0.56 retires" |
| own Yes bid out of the No book's asks | only the analyze unit case |
| own Yes bid out of the Yes book (old rule, wide path) | 4 FAIL (unit, chase YES, fill-retire, 0.53) |
| own No bid out of the Yes book (old rule, wide path) | 5 FAIL (incl. 2 older cases and chase NO) |
| `check_caps` after-fill block | only its case |
| `check_caps` 12 cap | only its case |
| `plan_market` 12 cap | only its case |
| format guard off | 6 FAIL, all format cases |
| H1 wrapper | only H1 |
| H2 cancel branch | only the 9.60 case |
| `set_mark` wide condition | only the mark case |
| waiver off in the cycle | 5 FAIL |
| `MAX_WIDE_MARKETS` check | only its case |
| the second `wide_fill_retire` in the re-quote loop | **ALL PASS** (J5, redundant) |

These agree with the builder's report of 23 reverts.

### Earlier paths, re-checked

- Caps: `git diff 65893ef -- pilot/exp_rewards.py` removes no line that assigns a `MAX_*`, `LOSS_STOP`, `ABSENT_*`,
  `STRAY_*` or `CANCEL_*` constant. The only removed assignments are `VERSION` and `MARKET_KEYS`. Added:
  `MAX_WIDE_MARKETS = 1`, `MAX_WIDE_MARKET_WORST = Decimal("12")`, `CLOB_BOOK_URL`. No flag or config key sets them.
  Unknown keys are still refused, and a non-bool `wide_book` is refused.
- Shutdown: unchanged apart from H1. The G1/G4/F1 cases pass.
- Cross-run count: unchanged apart from H2. The R1/F2/F3/G3 cases pass.
- The No-book subtraction now applies to every market. All 163 older cases still pass with it. It can only remove
  our own mirrored level from `no_best_ask`, which makes the cross check read the others' book.

### Scope

- `git status` at 06:33 UTC: modified `pilot/exp_rewards.py`, `pilot/EXP-REWARDS.md`,
  `pilot/experiments/rewards/rewards-example.json` (the builder), and three files under `studies/gaps/round4/` (other
  agents, not the builder). Nothing is changed under `live/` or `latency/`. `exp_bids.py`, `exp_fav.py`,
  `exp_release.py`, `smoke.py` and `V2-SIGNING-CHECK.md` are unchanged. There are no untracked files in `pilot/`.
- I found no home path, wallet address or key in the changed files.

### What I ran

- **Selftest** `cd pilot && .venv/bin/python -I exp_rewards.py selftest`: **196 checks; ALL PASS**.
- **Scenario copy** with 18 extra wide-book live runs (table above). The 196 checks also pass there.
- **15 reverts** (table above).
- **Format guard against the saved raw `/book` replies** (3 markets).
- **Network.** None. No commit, no push. Scratch files are in `r7/` of the session scratch directory and may be
  cleaned.

## Eighth review (version 1.5, after fixes)

Reviewer: independent, fresh context. I did not write the program, and I edited only this file. Scope: `git diff
65893ef -- pilot/` (`exp_rewards.py` +654/-52 against 1.4, of which the seventh-review fixes are about 240 lines),
`EXP-REWARDS.md` and the example config. I checked it against the seven required changes, addendum 2 of the live
rules, V2-SIGNING-CHECK.md and findings J1-J6. Review time 06:46-06:53 UTC by `date -u`.

### Verdict: PASS

No blocker and no major finding. 2 minor findings (K1, K2) and 3 nits (K3-K5). On every path I walked, the money
caps hold: 12 pUSD for the wide-book market while it is flagged, and 30 pUSD for the session across runs and
experiment names. The program never chases its own order beyond what J3 already named. After a fill it places no
order in the wide-book market, in this run or a later run of the same name. The format guard lets no mismatched or
unreadable market through, and it does not refuse every market.

### Seventh-review findings, checked against the current code

| # | Finding | Now | Revert on my copy |
| - | - | - | - |
| J1 major | wide-book rules held in memory for one run | `wide_history(name)` reads the earlier live records of the same name: wide cids from session-start `markets[].wide_book` and `wide_book_cid` and accepted market-checks; fills (assumed included); retires; last `placed` (mid, price) per side. `wide_history_refusal` refuses on a fill, a retire or non-zero carried exposure (carried counts across all names). `_cmd_run` refuses a config whose wide market differs from an earlier one, and records `refused` for the market. Rule (c) is seeded from the earlier run at the market check and in `wide_moved`. **Closed**, apart from K1 and K2 | fills branch off: its case FAILs. Retired branch off: 2 FAIL. Carried branch off: its unit case FAILs (the builder did not run this one). Config check off: 2 FAIL. Market-check reference off: 2 FAIL. `wide_ref` not set: 2 FAIL. Seeding in `wide_moved` off: its case FAILs. Each single wide-cid source off: ALL PASS, because the sources are redundant. Both session-start and market-check sources off: 2 FAIL |
| J2 minor | no data for the +5/+30/+120 min sale values | `mark_from_books` writes a `mark` record every `RECORD_EVERY_S` for a retired market that holds a position. It has each token's best bid without our orders, the marks and the filled shares. The report lines are still missing (disclosed); the data exists. **Closed** | record off: its case FAILs |
| J3 minor | stale own order moves the wide midpoint | `own_prices`: every own order with an id that is live, and in the wide market also those that closed less than `STALE_OWN_S` = 60 s ago. A post-error order with no id is still not subtracted (disclosed). **Closed**; nit K3 | stale part off: its case FAILs |
| J4 minor | one format-read blip retires the market | `format_refusal(retry=True)` at the 30-minute re-check: an unreadable format is read again after 5 s, a mismatch is not retried, and the start check has no retry. **Closed** | retry off: its case FAILs |
| J5 nit | redundant `wide_fill_retire` before `place` | kept, as I suggested | - |
| J6 nit | Yes at our own No's mirror | kept; post-only covers it | - |

### Minor

**K1. Removing the flag from the earlier wide-book market bypasses the cross-run refusal.** In `_cmd_run`,
`wide_history_refusal` runs only `if mk.get("wide_book")`. The other-market check runs only `if wide_cfg and other`.
So in a later run of the same name, a config that lists the earlier wide-book market **without** `wide_book: true`,
and names no other wide market, passes both checks. If the book has narrowed to two bands, the market passes the
ordinary checks and is quoted as an ordinary market. Then neither the 12 pUSD cap nor "no re-entry on a filled side"
applies to it. On a scratch copy (fake exchange, one record folder):

- Run 1: wide market, Yes filled 20 of 20, retired.
- Run 2, 20 minutes later: the same cid without the flag, book at ±0.01. It placed Yes 0.48 x 20 and No 0.48 x 20,
  then again at the GTD refresh, with recorded worst case **19.20** (carried 9.60 + 9.60).

With a 5 of 20 fill the worst case was 12.00. The 30 pUSD session cap holds, because the carried exposure is
counted. The path needs an operator to edit the config, which protocol.md does not allow during a session, and a
narrowed book. That is why I rate it minor and not major.

Fix (about 3 lines): in `_cmd_run`, apply `wide_history_refusal` to every config market whose cid is in
`hist["wide_cids"]`, flagged or not. Or refuse the config when `hist["wide_cids"]` is non-empty and differs from
`set(wide_cfg)`, which also covers the case of no wide market. Add the two-run case above.

**K2. History keyed by experiment name; the guide does not say to keep the name.** The builder disclosed this. I
confirmed it on the copy. After run 1 retired the wide market for a two-band move (no fill, nothing carried), run 2
under a new `name` quoted the moved book (Yes 0.54 / No 0.42). With a fill, the rename does not help, because carried
exposure covers all names and run 2 was refused. So no money cap is affected. The rules that a rename defeats are
rule (c), "retired for the session" without a fill, and "at most one wide market per session". Fix: one sentence in
EXP-REWARDS.md ("one session of the live rules = one experiment name; do not change `name` between its runs"). As an
alternative, read the history of all names for the `wide_cids` and `retired` sets.

### Nits

**K3.** In the wide market, a GTD refresh at the same price leaves both the stale and the new own order in
`own_prices` (`[0.48, 0.48]`). `analyze` then subtracts the size twice at 0.48. Suppose another maker of 20 has joined
at our price. On the copy, the bid book 0.30 x 200 / 0.48 x 40 read midpoint 0.50 and adjusted bid 0.30. The others'
0.48 was hidden for up to 60 s, which only delays the retire that this maker should cause (true midpoint 0.59). It
has no money effect: post-only, and no new price is chosen from it beyond one band.

**K4.** EXP-REWARDS.md, "Рынок с широким стаканом", second bullet: "рынок до конца запуска выбывает". The next
paragraph, and now the code, make it last for the whole session (all runs of the name). Wording only.

**K5.** H3 asked to reflow long docstrings. The seventh-review fix added a 164-character line in the `analyze`
docstring ("...closed less than STALE_OWN_S ago (live mode; ..."). Lines over 120 characters: 31 in 1.4, 37 now. The
other new ones are selftest lines.

### Wide-book scenarios, re-walked after the fixes (fake exchange, live mode)

| Scenario | Result |
| - | - |
| Both own orders resting | unchanged from the seventh review: midpoint 0.50 every minute, never chased (builder cases pass) |
| Only one own order rests (each side) | one order in 10 min, midpoint 0.50, not retired (case passes; `own_prices` now also covers adopted orders and unconfirmed cancels) |
| Yes filled 5/20 and 20/20 | No cancelled with confirmation, retired, `mark` record every minute; run 2 of the same name: market check `refused` ("had a fill"), nothing placed |
| Yes rejected at the post | a rejected quote is skipped as the rule (c) reference; the reference falls back to the earlier run's last order, or none |
| Others' book +1 tick / +half band / +two bands | unchanged (re-quote / one-band re-quote / retire); across runs: run 3 at 0.56 against run 1's 0.50 is refused at the market check; inside a run, before the first own order, 0.50 -> 0.56 retires and 0.50 -> 0.52 does not |
| Another maker inside the band | retire (as before); at our exact price after a same-price refresh, delayed up to 60 s (K3) |
| Book one-sided | pulled, back later, not retired (unchanged) |
| Restart in the middle | same config: refused after a fill, a retire or carried exposure; seeded rule (c) after a clean stop; another wide market under the same name: config refused; **flag removed: K1**; **name changed: K2** |
| Run 1 killed with orders resting | run 2 refuses at start (open orders found); a placed key with no terminal record is carried in full, so the wide market is refused |

### Format guard after the retry

`format_refusal` returns the mismatch at once, with no retry. With `retry` an unreadable format is read twice, at
the re-check only. An unknown `version` value counts as unreadable and is retried and then refused. `signs_v2` is
the SDK rule. The adapter's shape and token checks are unchanged. The start check has no retry, and a refusal there
writes a `refused` market-check, not a `retire`, so it does not block later runs. A re-check that still fails after
the retry writes a `retire`, which blocks the wide market for the session under J1's rule. That is the safe
direction. The guard-off revert fails all 7 format cases.

### Earlier paths, re-checked

- **Caps.** The diff against 65893ef removes only `VERSION` and `MARKET_KEYS`. It adds `MAX_WIDE_MARKETS = 1`,
  `MAX_WIDE_MARKET_WORST = 12`, `STALE_OWN_S = 60` and `CLOB_BOOK_URL`. No `MAX_*`, `LOSS_STOP`, `ABSENT_*`,
  `STRAY_*` or `CANCEL_*` assignment changed. The 12 pUSD check in `check_caps` follows the unchanged 30 pUSD
  check, and `m.worst_case` includes carried exposure of all names.
- **Shutdown.** Unchanged apart from H1. H1 revert: only H1 FAILs.
- **Cross-run count.** `carried_exposure` is unchanged apart from H2. H2 cancel-branch revert: only the 9.60 case
  FAILs. `wide_history` only reads records and does not touch the count.
- **Ordinary markets.** `own_prices` now subtracts every live own order with an id, not only `m.current`. That set
  is the same or more correct (unconfirmed cancels, adopted orders). `mark_from_books` now takes own live orders
  out before valuing at the midpoint, which is more correct. All 163 older cases pass.
- `wide_fill_retire` off: 2 FAIL. `wide_moved` off: 3 FAIL. Guard off: 7 FAIL.

### Scope

- `git status` at 06:52 UTC shows the builder's modified files `pilot/exp_rewards.py`, `pilot/EXP-REWARDS.md` and
  `pilot/experiments/rewards/rewards-example.json`. This file is modified too. Other agents changed or added files
  under `studies/gaps/round4/r04_first_takers/`, not the builder.
- `git diff 65893ef` is empty for `live/`, `latency/`, `exp_bids.py`, `exp_fav.py`, `exp_release.py`, `smoke.py`
  and `V2-SIGNING-CHECK.md`. No untracked files in `pilot/`.
- I found no home path, wallet address or key in the changed lines.

### What I ran

- **Selftest** `cd pilot && .venv/bin/python -I exp_rewards.py selftest`: **209 checks; ALL PASS**.
- **18 reverts**, each on its own copy with `exp_bids.py`, `smoke.py` and the example config, full selftest. They
  are listed in the tables above: J1 sources and branches, J2-J4, H1, H2, guard, `wide_fill_retire`, `wide_moved`.
  Every one FAILs except the two single wide-cid sources, which are redundant.
- **Scenario copy** with 4 extra cases: flag removed after a fill (K1, 5/20 and 20/20); rename after a fill
  (refused through carried exposure); rename after a retire (K2); same-price double subtraction (K3). The 209 checks
  also pass there.
- **Network.** None. No commit, no push. Scratch files are in `r8/` of the session scratch directory and may be
  cleaned.
