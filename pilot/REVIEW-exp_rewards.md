# Independent safety review of `pilot/exp_rewards.py` (first review and second review, 2026-12-01)

## Current verdict (second review, after fixes): PASS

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
