# Audit: lead 3 (daily crypto strikes, favourite at 0.95-0.98 in the last hour), archive replay

Auditor: independent agent with a fresh context, 2026-11-30, about 19:12-20:05 UTC. Checklist: `docs/audit-checklist.md`.
Own code: `studies/gaps/leads_archive_replay/lead3/audit/` (it does not import the author's code; `pmlab.stats.ratio_cluster`
is used because the protocol requires it). Own data: `data/leads_archive_replay/lead3/audit/` (7 MB; raw hours deleted
after use).

## Verdict: HOLDS. Decision after the audit: ARCHIVE-FAIL

**Corrected headline (same as the author's):** the rule failed by the protocol's stop. The 4th losing ticket came on
2026-08-19 at 15:15:35 UTC (will-the-price-of-bitcoin-be-between-66000-68000-on-august-19-2026). It was the 13th filled
ticket, on calendar day 2. Verdict sample: 13 tickets, 4 asset-days, total -36.41 USD, mean -2.800 USD a ticket, se 2.387,
t -1.17. My own replay of the two hours from the raw archive gives 14 tickets, 4 losing, -36.37 USD, and the same stop
at the same second. The stop does not depend on the first two days. With 2026-08-18 and 08-19 dropped, the 4th loss
comes at ticket 145 (2026-09-11 15:00:35 UTC), well before the 270-ticket volume condition. Over the whole archive,
for information only: 817 tickets, 314 asset-days, 38 losing (4.65%), -65.91 USD, -0.081 USD a ticket (se 0.116).

## Hashes and frozen files

- `protocol.md` sha256 = e214b0801823597dc03f7be4a12ab9d6756ae1bbf4cf67b17cc1f1ab082658a2 (checked at start and end).
  `git diff 4bab15b` shows no change to protocol.md or docs/forward-tests.md.

## Check 6: independent reproduction (raw hours downloaded again)

- **How the hours were chosen** (`audit/pick_hours.py`, fixed before I opened any per-hour author result). The candidate
  hours are the [endDate - 3600, endDate) hours of the 12:00 ET markets: 15 UTC to 2026-11-01, 16 UTC after, for the days
  2026-08-18..2026-11-29. They were sorted by sha1(tag), and I took the first 12: 09-19, 10-06, 09-06, 11-15, 11-25,
  10-03, 09-08, 11-26, 09-24, 09-15, 08-20 and 10-10. I added the two verdict hours, 08-18T15 and 08-19T15. All 14 hours
  had decisions. Downloads went through `audit/fetch.sh` (UA research-probe/1.0, one download at a time, no 429 or 403).
- **Market list from my own gamma pull** (`audit/gamma_pull.py`, `markets.py`). I pulled tag `crypto` with endDate
  14-18 UTC, and tag `hit-price` for the full day, on the same 14 days. That gave 2,014 markets.
- **My replay** (`audit/replay_audit.py`). It uses the receive clock, the opening state and then book, price_change,
  market_resolved and last_trade_price rows in (receive time, row_ordinal) order. It polls on the 5 s grid, applies the
  trigger and retry rules and fills a 10 USD FAK on the book at t_d + 2 s. The fee is 0.01 p(1-p).
- **Comparison** (`audit/compare.py`). The author had 111 order decisions (98 filled) and my replay had 110 (100
  filled). 94 filled markets are common to both.
  - Outcome: same in 94 of 94.
  - Loser count: 9 losing tickets in each replay, in the same markets.
  - Total: author -53.99 USD, audit -54.19 USD.
  - On the 94 common markets the trigger second, limit, shares, cost and fee are identical in 70 to 79 of them. In the
    rest the trigger comes at another poll (for example ETH between 1900-2000 on Aug 19: author 15:00:10 at 0.974,
    audit 15:00:00 at 0.977). 4 markets were filled only by the author and 6 only by me, all of them winners at
    +0.23 to +0.52 USD.
- **Caveat on my own replay.** My replayed best prices match the recorded `best_bid_ask` rows at only 48 of 98 order
  decisions that have a recorded row. The author reports 99.76%. The ticket-level timing differences are therefore more
  likely a flaw in my quick replay than in the author's, and I did not reproduce the author's 99.76% gate figure on my
  own. This does not touch the decision. The four losers that fire the stop are filled by both replays, and each is
  backed by trade prints and gamma outcomes (below).

## Re-aggregation and the decision rule (`audit/verdict.py` on out/tickets.csv)

- Verdict sample in t_d order: n 13, asset-days 4, calendar days 2, losing 4, total -36.41. `ratio_cluster` gives
  -2.8005, se 2.3865, t -1.17. The stop fires on row 13 at 2026-08-19 15:15:35. The volume conditions are not reached:
  V1 13/270, V2 4/120, V3 2/42. The checkpoint C1 was removed in rules file 1.3 and is correctly not applied.
- Whole table: 817 / 314 / 38 / -65.91 / -0.0807 (se 0.1155, t -0.70). Every number matches results.md.
- Accounting:
  - Single-level fills (662): fee and result recomputed with zero difference (< 1e-15).
  - Rule breaches: no ask outside [0.95, 0.98), no level under 10 USD, no wide book, no average above the limit, no
    second ticket in one market and no t_d at or after close. P3 = TRUE confirmed.
- Order of the sample: the protocol says "from the first archive day". All 13 tickets lie in the hours 2026-08-18T15
  and 08-19T15. Nothing was lost to hours before them, apart from the hit-price gap below, which cannot remove a loss.

## Market list

- On the 14 days my list and the author's agree on all 1,980 of the author's markets, with identical endDate,
  closedTime and outcome. Every gamma fee rate is 0.01. No outcome field is used to select markets: both lists come from
  slug patterns and tags.
- **Finding (minor):** 34 markets are missing from the author's list. They are the hit-price markets of the event
  "what-price-will-{ethereum,solana,xrp}-hit-on-august-17", whose slugs have no year. Their window is 2026-08-18
  03:00-04:00 UTC, inside the archive and before the verdict sample. Adding them can only add tickets before the stop.
  Hit-price tickets had 0 losses in 56, so they would most likely add winners. Even a loss would only make the stop fire
  earlier. This cannot turn the FAIL into a pass or into INCONCLUSIVE. Other days were not pulled in full, so similar
  slug gaps elsewhere are not excluded. They also cannot change the decision, which is reached on day 2.
- The author's classes include HYPE, BNB and DOGE daily Up/Down. My pull confirms that these exist.

## Check 1: look-ahead

- Decisions use the book replayed at t_d on the receive clock, and fills use the book at t_d + 2 s. Both are read from
  the code and reproduced by my replay with the same losers.
- The opening state of 08-19T15 is fresh: `book_as_of` is 14:59:53-14:59:59 for the verdict markets. The limit is the
  trigger ask, as the rule says.
- Nothing about the outcome enters a decision. Lead-1 questions do not apply here.

## Check 2: fills

The prints in the seconds around each verdict loss:

- ETH above 2000 (favourite No, limit 0.976): BUY prints at 0.976 at -0.23 s, -0.21 s, +0.86 s and +1.18 s from t_d.
- BTC 66-68k (favourite Yes, limit 0.965): prints at 0.960 (-2.1 s) and 0.963 (-0.6 s).
- The two ETH between bins have no prints within 15 s. Their fills rest on the replayed book only, which is in line with
  the recorded rows in the author's match check.

Fill rate by outcome, from the author's table: losers filled 38 of 38, winners 779 of 834. The 55 never-filled markets at
an assumed fill would add +16.7 USD over the whole archive, and the total stays negative. This bias works against the
rule, not for it.

## Outcomes

All 38 losing tickets plus 20 random winners (seed 7) were checked against gamma `/markets?slug=&closed=true`
`outcomePrices` (`audit/outcomes.py`): 58 of 58 agree. On my 14 days, all 1,980 outcomes also agree with my own pull.

## Departures and choices made after results

- The NOTES_IMPL choices (1-15) were dated before the main run.
  - The closest one to a judgement call is choice 8 (drop after an out-of-range ask only after a miss). It cannot change
    which markets lose.
  - The 3 tickets after endDate add +1.03 USD.
- The only post-result scripts are information checks: check_side.py and losers_underlying.py.
- **The split by the discovery period is real.**
  - Before the discovery period: 485 tickets, 35 losing, -0.34 USD a ticket.
  - Inside it: 307 tickets, 3 losing, +0.29 USD a ticket.
  - This is the classic look of a lead found after looking. By the protocol the split has no role in the verdict.

## Statistics (check 4)

- Errors are clustered by asset-day as the protocol requires.
- The stop is carried by one day by construction. It is robust anyway: without the first two days the rule still hits
  4 losses at ticket 145.
- Losses come in bundles: one BTC or ETH move through a strike takes the "above" market and both neighbouring "between"
  bins (6 tickets each on Aug 19, Oct 8 and Oct 19).

## What a live program would get (200 EUR, 10 USD tickets)

About 7.8 signals a day, mostly in one hour (15 or 16 UTC). With the live limit of 2 open tickets that is about 2
tickets a day, or 14 a week, tying up 20 USD.

Expected result at the archive's -0.08 USD a ticket: about -1 USD a week. The spread is very wide, because one losing
day costs 10-30 USD against wins of 0.2-0.6 USD. At the archive loss rate of 4.65%, a 14-ticket week loses at least one
ticket about 49% of the time.

Other takers do take the same level in the same seconds (the 0.976 prints above). Live fills would be no better than
paper. The expectation is zero or negative.

## To trade this live you would need

A different rule, under a new protocol. The archive shows that a 0.95-0.98 favourite in the last hour loses through
strike crosses of 0.4-5.7% at a rate above break-even (4.65% against 3.37%) in two of the four months. The idea that
results.md lists as not tested is a fair-value filter: the spot price's distance to the strike, measured against
volatility and the time left. It would have to be frozen before any data and tested out of sample, both on this archive
and forward. Nothing in this lead, as frozen, justifies money.
