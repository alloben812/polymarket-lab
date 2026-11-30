"""Assembles addendum_1_results.md from the hand-written head below and out/add1_tables.md (made by add1_analyze.py).
usage: python3 -I add1_report.py <study_dir>
The clock lines and sha256 values are taken at run time (date -u equivalent via time.gmtime, sha256 of addendum_1.md)."""
import sys, time, hashlib

S = sys.argv[1]
sha = hashlib.sha256(open(f"{S}/addendum_1.md", "rb").read()).hexdigest()
now = time.strftime("%H:%M:%S", time.gmtime())
tables = open(f"{S}/out/add1_tables.md").read()
head = f"""# Addendum 1 results: what a buyer with a signal gets, by delay of the signal and by size of the order

Addendum: `addendum_1.md` (frozen, not edited), sha256 at the start `b5c61a2a1856c622025a1296475fdcb4e9c961a9e96f60113a473718999ed3d2`, at the end `{sha}`
(frozen value `b5c61a2a1856c622025a1296475fdcb4e9c961a9e96f60113a473718999ed3d2`). Clock from `date -u`: started 21:38:16 UTC, run 21:41-22:01 UTC, tables and text
finished {now} UTC. Implementation choices and the hand check: `NOTES_ADDENDUM_1.md`; the hand check output: `out/add1_hand_check.txt`.

## Summary in five lines

1. Without a signal (B0, he follows every jump of the main events with a real order walking the asks up to best ask + 0.02) the buyer loses at every delay and size: at a 5 s delay -2.7 thousand USD a week with 50 USD orders (95% interval -3.6 to -1.7 thousand), -19.8 thousand with 500 USD, -89 thousand with 5,000 USD; per dollar filled about -10 to -17 cents; the loss does not go away with a later order (-3.1 / -30 / -282 thousand a week at 120 s).
2. A buyer who knows that the move still holds 10 minutes later (S1) makes little when he sells at +600 s: +0.6 thousand USD a week at 5 s with 50 USD (interval +0.2 to +1.1 thousand), +0.4 thousand with 500 USD (interval -2.3 to +3.7), -13.6 thousand with 5,000 USD; per dollar +3.7 / +0.4 / -3.9 cents. A real move earns only +3.7 cents per dollar (the price after the jump already contains most of it) while the other 38% of events lose 35 cents per dollar, so a real signal would need a precision of about 0.90 (50 USD), 0.99 (500 USD) and more than 1 (5,000 USD) at 5 s to break even by exit; if the position is held to the result the same S1 earns +1.5 / +3.3 / -10.2 thousand a week at 5 s and +1.7 / +15.8 / +123.8 thousand at 120 s (interval of the 5,000 USD cell +28 to +219 thousand) and needs a precision of 0.77 / 0.90 / more than 1 at 5 s and 0.74 / 0.71 / 0.64 at 120 s.
3. A buyer who knows the official result (S2, an oracle, not a signal anyone has) makes +16.2 thousand USD a week at 5 s with 50 USD (interval +13.3 to +19.4), +80 thousand with 500 USD, +225 thousand with 5,000 USD, and +22 / +181 / +1,010 thousand at 120 s: that is the ceiling of the prize on these events; it is about the same in the three phases of the match (26-29 USD per event at 50 USD, 5 s) and grows with a later order, not with a faster one.
4. The book limits the size: of 5,000 USD sent per event only about 18-19% is filled at 5 s (0.48 million of 2.6 million over 519 events) and 58% at 120 s; of 500 USD 52% / 81%; of 50 USD 87% / 93%; the mean price paid is 0.4 / 0.8 / 1.1 cents above the best ask at 5 s for 50 / 500 / 5,000 USD (0.15 / 0.3 / 0.8 cents at 120 s); the cap of best ask + 0.02 is what stops the larger orders.
5. All of it is 519 out-of-sample events (113 soccer-top-ml, 406 soccer-other-ml; 49 in-sample events kept apart) from 73 of the 79 processed hours, scaled by 15.4 to the 1,218 candidate hours: the intervals cover the draw of matches, not the draw of hours; S1 and S2 are oracles (S1 does not tell whether a later goal reverses the move), no event of the sample lies within 600 s of an official resolution, and a resting 5,000 USD quote that others see is not in recorded data.

## What was done

- Events: the 568 events of the main run at D = 5 s (519 out-of-sample: 113 soccer-top-ml, 406 soccer-other-ml; 49 in-sample), taken from the event tables of the main run (`ev/`, rows D = 5; the same 568 as `out/events.csv`); the 79 processed hours of the main results.md, 73 of them with at least one event. Matches processed (the bootstrap universe, as in the main run): 1,859 out-of-sample (103 + 1,756), 59 in-sample.
- The extracts of the main run were not on disk (deleted after compute; the task text said they were kept): all 73 hours were downloaded again by the archive rules (research-probe/1.0, one download in flight, the main run's lock file, no 429 and no 403 seen, no login, no key). No hour failed, so no event was dropped for a missing hour. Previous hour only when an alive test reaches into it, next hour only when an order or exit moment does.
- Orders: 568 events x 5 delays x 3 sizes x 3 buyers = 25,560 rows (22,440 orders sent: B0 and S2 on every event, S1 only on events where the move is real). None was dropped for liveness and none for a market resolved before the order moment. Replay check at the order moments: replayed best bid and ask equal to the last recorded `best_bid_ask` in 2,838 of 2,840 order moments (99.93%; delay 5 s: 568 / 568; 15 s: 567 / 568; 30 s: 568 / 568; 60 s: 567 / 568; 120 s: 568 / 568); the gate of 97% is passed.
- S1: the share of events where the move is real is 62.0% of the out-of-sample events (63.4% of all 568). The mid at t0 + 600 s is missing (book not two-sided or spread above 0.10, the rule of V_mid10 of the main run) in 59 of the 568 events; they count as not real (conservative for S1; B0 loses 24.6 cents per dollar there at 500 USD, 5 s, against 11.7 cents on the others, so they are mostly moves that did not hold anyway).
- Hand check of three events with naive loops: all 72 compared lines equal (`out/add1_hand_check.txt`).
- Rows: `out/addendum_orders.csv` (one row per order sent, 22,440 rows: buyer, delay_s, size_usd, sample, family, match, market, t0_utc, direction_of_move, real_move, bought_side, best_ask, dollars_sent, dollars_filled, shares, mean_price, fee, exit_value, hold_value, result_exit, result_hold, last_event, exit_resolved_before_600s). exit_value is net of the exit fee, results are after entry and exit fees. Per-hour rows: `data/soccer_follow_books/add1/rows/`. Summary with all intervals (also per dollar and per event): `out/add1_summary.json`.

## What this cannot tell, and what the numbers do not say

- Hours: 73 of 1,218 candidate hours (a random sample by the sha1 order of the main run). Weekly numbers are totals x 15.418 / 13.506 weeks; the intervals resample matches only, not hours. The in-sample numbers rest on 49 events and have no role.
- The sizes of 500 and 5,000 USD walk the displayed book only up to best ask + 0.02; a larger order that took more levels would pay more and is not measured. The book at the order moment is the recorded one without the order's own effect, and without a resting quote.
- S1 is "the mid 600 s later is at least 0.10 beyond the old level", not "the goal stands". It knows ten minutes of the future. The break-even precision is for a signal that is wrong at random with the same gain and loss as B0 on the events it marks; a real feed would also be late by its own delay (the delay axis is that).
- S2 is valued by the hold only (it buys the side the official result pays, up to 0.97); its exit columns are shown only in the split tables for information. S2 events with the paid side already near 0.97 are not filled above it.
- The split "last event of a market before its resolution against earlier events" cannot be told directly from the data: the hours are a random sample, so only the last event inside the sample can be marked (454 of 519 events are such), and no event of the sample has the official resolution within 600 s after it (the markets resolve much later). The third split, by minutes since the scheduled start, is the nearest data-based proxy: late events (75 minutes and later) are where S1 by exit does best (+8.0 cents per dollar at 5 s, 50 USD, against +0.7 in the first 45 minutes) and B0 does worst (-13.7 against -7.0 cents); S2 by hold is flat across the three phases.
- No PASS / FAIL: the tables measure a prize.

## Reported
"""
open(f"{S}/addendum_1_results.md", "w").write(head + tables)
print("written", now, sha)
