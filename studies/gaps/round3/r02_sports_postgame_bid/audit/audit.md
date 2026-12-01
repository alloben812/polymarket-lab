# R3-02 (R09, sports after the game: a resting bid on the decided winner): independent audit

Auditor: an independent session that did not write the executor's code. Started 2026-12-01 02:25:37 UTC and finished computing 02:32 UTC (`date -u`), well inside the 40-minute budget. One process at a time, no network requests, no files of the executor or frozen files edited, no git commit.

## Verdict: WEAKENED

**The rule as written gives KILL, and I get the same deciding numbers with my own code.** D3(p) at 50 USD is 0.781 / 0.601 / 0.434 / 0.254 USD a day at 0.990 / 0.995 / 0.997 / 0.999. That is below 1.00 at all four levels. None of the INCONCLUSIVE conditions holds.

The KILL is still weaker than results.md says, for two reasons:

1. **The KILL depends on the 2-second clause of the data-API match check.** That check failed because of a clock offset, not because the archive is missing trades. The archive prints sit a steady, median ~2.0 s before the data API's block timestamps (p10 to p90: 3.0 s to 1.3 s earlier). The archive has the same number of trades as the API (1,043 prints against 1,051 API trades on the 20 validation markets). With a 5 s window the match is 971 of 1,051 = 92.4%, above the 90% bar.
2. **Used as information, the API tape gives D3 above 1.00 at two levels.** I extended the orders past the coverage end with the 601+37 tapes already on disk. That gives 1.522 at 0.990 and 1.239 at 0.995, with both halves positive at both levels. Under that reading the rule would say CANDIDATE.

results.md explains the 45.9% as an incomplete archive ("fills from it are a floor", "archive prints miss half of the API trades"). That is not what the data show. Its claim that "a longer window is not testable here" is also wrong: the tapes were on disk.

The verdict also rests on very few fills: 4 orders with a fill at 0.990. One more 50 USD Part F fill at 0.990 adds about 0.29 USD a day, which takes D3 there from 0.781 to about 1.08.

Protocol verdict from my own numbers: **KILL**, under the frozen rule.

## Frozen files

`git diff 62b889f` shows nothing for `protocol.md`, `round2/COMMON.md` and `round1/COMMON.md`. Their sha256 are the same as at 62b889f and as in results.md:

- protocol.md: cd01a3dd…2fd31f
- round2/COMMON.md: 127c04a6…071bbe8
- round1/COMMON.md: 1751e693…f11f1f38

The coordinator's rulings at the end of protocol.md were applied: Part S scaled by its 1,218 hours, the 1.00 threshold, the 90% match check, the cap of 40 hours.

## What I recomputed and what matched (own code in `audit/`, no executor function imported)

| check | script | result |
|---|---|---|
| Data-API match check on the 20 validation markets (same selection rule: alive events with at least 5 archive prints, first 20 in sha1 order of the cid) | `a1_match.py` | 482 / 1,051 = 45.86% at 2 s on venue timestamp: **exact match**. Using receive time instead: 504 / 1,051 = 47.95%. At 5, 10, 30 s and with no time limit: 971 / 1,051 = 92.39%. Every market's median offset (archive minus API) is between -1.7 and -3.0 s. |
| Fills, 200 USD account, D1 to D4, all 8 cells, from the stage-1 event records with my own fill rule, pair rule, order end, tick and cross checks, cash model and scaling | `a2_account.py` | **All exact.** D3 at 50 USD: 0.781 / 0.601 / 0.434 / 0.254. At 200 USD: 1.348 / 0.809 / 0.485 / 0.316. Halves at 50 USD: 0.294 / 0.487, 0.301 / 0.301, 0.180 / 0.254, 0.123 / 0.130. Placed, taken and filled counts: 4932 / 556 / 4, 4828 / 556 / 12, 4784 / 554 / 13, 4525 / 549 / 22. Not placed by tick / cross / closed first: 0 / 17 / 8 up to 86 / 338 / 8. Scale factors S 0.15157 and F 0.58227 USD a day per USD of sample net (days 94.54 and 101.54). Top-1 and top-3 game shares 0.38 / 0.90 at 0.990. |
| D1, D2 | `a2_account.py` | 5,670 events, 4,957 alive (S 4,047, F 910), 2,612 games. 3,031 alive events left-open. Wrong readings: 1 of 4,957 = 0.020%, Wilson 0.0036% to 0.114%; per game 1 / 2,612, Wilson 0.0068% to 0.217%. The wrong one is `scoc-kir-rut-2026-09-12-kir`. 0 alive events without a 0/1 result (my reading of gamma outcomePrices). 0 without a book state at t0. |
| Stage 1 replayed from the raw hour extracts. Hours fixed by sha1('R3-02-audit:'+tag) before any value was read: Part S 2026-11-06T18 and 2026-09-20T03, Part F 2026-10-06T15 and 2026-11-12T05 (315 eligible markets) | `a3_replay.py` | My own sequential replay (full book, no zone filter), event search, liveness from book-type rows, book at t0, book exit and print count. **218 events in both, 0 differences** in q, side, left-open flag, alive, best ask at t0, size ahead at all four levels, book-exit time, prints in the hour and 0/1 result. No event that only one side found. Part F eligibility re-derived from the universe file: 0 violations. |
| Mirror token | `a4_tokens.py` | In 38 markets of the two Part F hours the second token has a few book rows (1 to 237 against thousands). At equal timestamps its best bid equals 1 minus the stored token's best ask in 433 of 433 snapshots, so the one-stored-token replay loses nothing. |
| Taker-side convention | `a6_takerside.py` | All prints of the two Part F sample hours against the last best_bid_ask before them. BUY prints: 3,927 at the ask against 575 at the bid. SELL prints: 1,292 at the bid against 179 at the ask. So `side` is the taker side, as the executor found. `out/check_taker_side.csv` (01:32) predates `state2.pkl` (01:41), so it was settled before fills were computed. The API side field agrees on all 482 matched trades. |
| Part F candidate list and the 40 hours | `a7_candidates.py` | 2,365 candidate hours rebuilt from the universe file: identical to the executor's list. Its first 40 in sha1 order equal the 40 extracted hours. |
| Requests | `requests.log`, `net.py` | Hosts: huggingface.co (176 requests, all 200) and data-api.polymarket.com (639 x 200, 1 x 429, 1 x 000). Both are on the allowed list of round2/COMMON.md. User-Agent research-probe/1.0. A 2.05 s spacing between request starts per host is enforced by a lock file across processes; the log stamps completion times, so 13 and 49 gaps under 2 s in the log are not breaches. 429 leads to a 90 s pause. No wallet fields are kept in the tapes. I found no breach. |

Points the task asked about specifically:

- **Side known at q.** Event search uses only rows received by q. The run end b is used only to confirm the hold is still on at q.
- **Fills.** They use only prints received after t0 and up to the order end (plus 1 s after a book exit). They count only after the displayed size at exactly p at t0 has traded.
- **Crossing orders.** No order with a side ask at or below p at t0 was placed. The executor's best ask at t0 was confirmed on the sample, and my account applies the cross rule itself.
- **Losses.** Losing fills enter the totals as -shares x p. The single wrong reading got no fill in any taken order.
- **Liveness.** Applied as written: at least one book-type row of either token in [q-120 s, q], deciding numbers on alive events. Not alive: 12.6%.

## Findings, each with its size

1. **The 45.9% match comes from a clock offset; the archive is not missing trades.** Material: it decides which branch of the rule applies. The rule itself was applied correctly.
   - The archive (venue timestamp) is a steady median ~2.0 s earlier than the API block timestamp, which is whole seconds and includes the block lag.
   - Trade counts are equal: 1,043 archive prints against 1,051 API trades.
   - Price plus size matches at any time offset for 92.4%, and all of those fall within 5 s.
   - The frozen text says "within 2 s", so archive prints only, with orders censored at the coverage end, is what the rule says. KILL follows from the rule.
   - results.md (item 1, Ideas) reads the 45.9% as an incomplete archive and calls the archive fills a floor. That reading is wrong.
2. **With the API tape, D3 goes above 1.00 at two levels** (information, not the rule; `a5_api_info.py`). Material for what may be said.
   - Set-up: orders end at the earliest of book exit and market_resolved row (both inside the coverage), gamma closedTime and q + 6 h. Fills are archive prints inside the coverage plus API taker trades with block time after h1 and after t0. Same queue rule, pair rule and cash model.
   - D3 at 50 USD: **1.522 / 1.239 / 0.809 / 0.425**.
   - Halves: 0.294 / 1.228 and 0.425 / 0.813 at 0.990 and 0.995, all positive.
   - Orders with a fill: 8 / 18 / 19 / 26. Taken orders: about 505.
   - Limits of this number:
     - 16 to 18 taken orders had no tape on disk and got archive fills only, which understates the number.
     - Trades within the ~2 s lag right after h1 may be counted twice. That is small.
     - p* = 0.990 rests on 8 fills, and the top 3 carry 0.88 of 1.52.
   - results.md's "API-tape reading" table swaps the tapes in only inside the coverage hour, so it cannot show this effect. Its statement that "the floor is not far below the API reading" does not hold for the longer window.
3. **Fragile point value.** At 0.990 the margin to 1.00 is 0.22 USD a day. One more 50 USD fill in Part F adds 0.505 x 0.582 = 0.29. results.md's bootstrap 5th to 95th percentile is 0.116 to 1.623 at 0.990 and 0.235 to 1.024 at 0.995. results.md does report this (item 5).
4. **Capital lock decides as much as the market** (already in results.md, confirmed). 4,376 of 4,932 placed orders at 0.990 are skipped for capital. Most of the capital goes to left-open holds at hour start + 301 s.
5. **Code provenance (minor).** `sim2.py` is modified after the run that wrote `state2.pkl` (file times 02:15 against 01:41; git shows `sim2.py` and `final.py` modified, and results.md is not committed). My recomputation reproduces every deciding number, so this has no effect on the numbers.
6. **Halves (D4) are attributed from one account run** rather than two separate account runs. The protocol allows this reading. It has no effect here because no level reaches 1.00.

## What is safe to say and what is not

Safe to say:

- Under the frozen rule (archive prints only after the 2 s match check failed, orders censored at the end of the one recorded hour), D3 at 50 USD is below 1.00 at all four levels and the pre-registered verdict is KILL.
- The wrong-reading rate is small: 1 of 4,957 alive markets, Wilson upper bound 0.11%. The single loss was a thin-book false hold, not a score reversal.
- Inside one recorded hour, the queue at 0.990 (median 12,672 USD ahead) and a 200 USD account's capital lock leave only a handful of fills.

Not safe to say:

- That the archive tape is incomplete, or that the archive fills are a floor because prints are missing. The archive and the API hold the same trades, about 2 s apart.
- That R09 is "closed for recorded books" in substance. The KILL hinges on right-censoring at the coverage end, which followed from the 2 s tolerance. With the post-coverage API tape (information), D3 is 1.52 at 0.990 and 1.24 at 0.995 with positive halves. Any rerun, or a new protocol that fixes the match window to the measured block-time lag, needs the coordinator's word. It must not be treated as a re-reading of this test.
- That a CANDIDATE would follow under the API reading with any confidence: it rests on 8 to 18 fills and on selecting p* among four levels.

Scripts: `audit/a1_match.py`, `a2_account.py`, `a3_replay.py`, `a4_tokens.py`, `a5_api_info.py` (information only), `a6_takerside.py`, `a7_candidates.py`. Run each with `python3 -I`; each reads only files on disk.
