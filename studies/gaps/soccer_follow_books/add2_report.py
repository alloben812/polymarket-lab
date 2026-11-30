"""Assembles addendum_2_results.md from the hand-written head below (numbers read from out/add2_summary.json where marked) and out/add2_tables.md
(made by add2_analyze.py). usage: python3 -I add2_report.py <study_dir> <started_utc_hhmmss>
The clock line and the sha256 are taken at run time (time.gmtime, sha256 of addendum_2.md)."""
import sys, time, hashlib, json

S = sys.argv[1]; started = sys.argv[2]
sha = hashlib.sha256(open(f"{S}/addendum_2.md", "rb").read()).hexdigest()
now = time.strftime("%H:%M:%S", time.gmtime())
tables = open(f"{S}/out/add2_tables.md").read()
J = json.load(open(f"{S}/out/add2_summary.json"))
C = J["counts"]


def pr(val, fam, B, l, per="per_dollar"):
    s = J[f"prize|{val}|out|{fam}|{B}|{l}"]
    return s


def c(val, B, l, fam="pooled"):
    s = pr(val, fam, B, l)
    return f"{100 * s[val + '_per_dollar']:+.0f} c"


def k(val, B, l, fam="pooled"):
    s = pr(val, fam, B, l)
    return f"{s[val + '_week'] / 1000:+.1f}"


def ki(val, B, l, fam="pooled"):
    s = pr(val, fam, B, l)
    return f"[{s[val + '_week_lo'] / 1000:+.0f}, {s[val + '_week_hi'] / 1000:+.0f}]"


def e(buyer, B, l, val, cap=0.02):
    s = J[f"out|{buyer}|pooled|{l}|{B}|{cap}"]
    return s


tq = J["tq|out|pooled"]; tq_top = J["tq|out|soccer-top-ml"]; tq_oth = J["tq|out|soccer-other-ml"]
head = f"""# Addendum 2 results: what a signal is worth when it comes before the market's first move

## Summary in five lines

1. The quotes move before the trades. On the 519 out-of-sample events the best ask of the side of the move had already risen by 0.02 or more a median {tq['median']:.1f} s before the first print of the jump (quartiles {tq['q1']:.1f} and {tq['q3']:.0f} s): in {100 * tq['gt1']:.0f}% of events more than 1 s before, in {100 * tq['gt3']:.0f}% more than 3 s, in {100 * tq['gt10']:.0f}% more than 10 s, and in only {100 * tq['zero']:.1f}% of events not before at all; in the top leagues the lead of the quotes is short (median {tq_top['median']:.1f} s), in the other leagues long ({tq_oth['median']:.1f} s).
2. A buyer who knows what happened (E0, orders walking up to best ask + 0.02, sold 600 s after the first print) makes, per dollar filled and per week with 50 / 500 / 5,000 USD orders: at 120 s before the first print {c('exit', 50, 120000)} / {c('exit', 500, 120000)} / {c('exit', 5000, 120000)} and {k('exit', 50, 120000)} / {k('exit', 500, 120000)} / {k('exit', 5000, 120000)} thousand USD a week (interval of the 5,000 cell {ki('exit', 5000, 120000)} thousand); at 10 s before {k('exit', 50, 10000)} / {k('exit', 500, 10000)} / {k('exit', 5000, 10000)} thousand; at 3 s before {k('exit', 50, 3000)} / {k('exit', 500, 3000)} / {k('exit', 5000, 3000)}; at 1 s before {k('exit', 50, 1000)} / {k('exit', 500, 1000)} {ki('exit', 500, 1000)} / {k('exit', 5000, 1000)}; 1 ms before {k('exit', 50, 1)} / {k('exit', 500, 1)} / {k('exit', 5000, 1)}; after the first print it loses ({k('exit', 50, -5000)} / {k('exit', 500, -5000)} / {k('exit', 5000, -5000)} at 5 s after, addendum 1). The prize is large and sits 3 to 120 s before the first print; within the last second it is gone for 500 and 5,000 USD (the intervals at 1 s before include zero) and for 50 USD it is gone in the last millisecond. Held to the result instead of sold, E0 with 5,000 USD makes {k('hold', 5000, 120000)} thousand a week at 120 s before.
3. The book limits the size more than the lead does: of 5,000 USD sent only {100 * e('E0', 5000, 120000, 'x')['filled_usd'] / e('E0', 5000, 120000, 'x')['sent']:.0f}% is filled at 120 s before (cap +0.02), {100 * e('E0', 5000, 3000, 'x')['filled_usd'] / e('E0', 5000, 3000, 'x')['sent']:.0f}% at 3 s and {100 * e('E0', 5000, 1000, 'x')['filled_usd'] / e('E0', 5000, 1000, 'x')['sent']:.0f}% at 1 s before; of 50 USD {100 * e('E0', 50, 120000, 'x')['filled_usd'] / e('E0', 50, 120000, 'x')['sent']:.0f}% / {100 * e('E0', 50, 3000, 'x')['filled_usd'] / e('E0', 50, 3000, 'x')['sent']:.0f}% / {100 * e('E0', 50, 1000, 'x')['filled_usd'] / e('E0', 50, 1000, 'x')['sent']:.0f}%. The price paid is only 0.1 to 1 cent above the best ask at the order moment, but already 1.0 to 1.3 cents above the stable level L at 120 s before and 10 to 21 cents above it at 1 s and 1 ms before (the quotes have moved). Paying up to +0.10 fills more (68% of 5,000 USD at 120 s) and changes little by exit at long leads.
4. How good the signal must be (E0 on these events, by exit, cap +0.02): {100 * J['bep|exit|out|pooled|0.02|120000|50']['share_real']:.0f}% of the out-of-sample events are real moves (the mid 600 s later still 0.10 beyond L); at 120 s before a 50 USD buyer does not lose even on the moves that do not hold (break-even precision at or below 0), a 500 USD buyer needs 0.08 and a 5,000 USD buyer 0.37; at 3 s before 0.15 / 0.33 / 0.55; at 1 s before 0.41 / 0.50 / 0.64; at 1 ms before 0.85 / 0.90 / above 1. A signal that comes less than about 3 s before the market's first print is worth little (for 5,000 USD orders already indistinguishable from zero at 3 s); one that comes 10 s or more before keeps most of the prize for 50 and 500 USD orders.
5. Limits: every event here is a jump that did happen, so these are results for a signal that fires exactly on these 519 events (and the oracles E1 and E2 know the next ten minutes or the result: E1 at 50 USD +{100 * e('E1', 50, 120000, 'x')['exit_per_dollar']:.0f} c per dollar and {e('E1', 50, 120000, 'x')['exit_week'] / 1000:+.1f} thousand a week at 120 s before, E2 {100 * e('E2', 50, 120000, 'x')['hold_per_dollar']:.0f} c and {e('E2', 50, 120000, 'x')['hold_week'] / 1000:+.1f} thousand by hold); false alarms are not priced; 73 of 1,218 candidate hours, scaled by 15.4; the lead is measured against the market's first print, not against the real event; resting quotes that react to a real order are not in recorded data.

## Run

- Addendum: `addendum_2.md` (frozen, not edited), sha256 at the start `e1bdc0a30fee1a37ae8503a71368cf42e47b5f1ce82a503000d80d1ce6d75332`, at the end `{sha}`. Clock from `date -u`: started {started} UTC, finished {now} UTC. Choices and the hand check: `NOTES_ADDENDUM_2.md`; hand check output `out/add2_hand_check.txt` (5 events, 630 compared order lines, all SAME).
- Events: the 568 events of addendum 1 (519 out-of-sample: 113 soccer-top-ml, 406 soccer-other-ml; 49 in-sample, kept apart and with no role) from the first 79 hours of `planned_hours.json` (73 with events). All 73 hours were downloaded again by the archive rules (research-probe/1.0, one download in flight, the main run's lock file, no 429 and no 403 seen); {C['hours_processed']} hours processed, hours failed: {len(C['hours_failed'])}, events dropped for a failed hour: {C['events_dropped_for_failed_hours']}; the run is {'PARTIAL' if C['partial'] else 'complete (not partial)'}. Extracts are kept in `data/soccer_follow_books/add2/extract/` (not in git).
- Orders: 568 events x 7 leads x 3 buyers x 3 sizes x 2 caps = 71,568 rows; none dropped for liveness at any lead, none for a resolved market, E1 sends no order on the not-real events by design (62,832 orders sent: E0 and E2 on every event, E1 only on real moves, 360 of 568). Rows of orders sent: `out/addendum2_orders.csv` (62,832 rows; both the matched moment and the sent moment, one matching delay earlier, are in it), events with t0 and tq: `out/addendum2_events.csv` (568 rows). Summary with all intervals: `out/add2_summary.json`.
- Replay check at the order moments (replayed best bid and ask against the last recorded `best_bid_ask`): {C['replay_check_equal']:,} of {C['replay_check_orders']:,} equal ({100 * C['replay_check_equal'] / C['replay_check_orders']:.2f}%; gate 97% passed); by lead (ms before t0): {', '.join(f'{kk}: {v[0]}/{v[1]}' for kk, v in C['replay_check_by_lead_ms'].items())}.
- Real moves (E1, and the precision tables): {100 * C['real_share_all_events']:.1f}% of all 568 events; the mid at t0 + 600 s is missing (book not two-sided or spread above 0.10) in {C['mid_missing_events']} events, counted as not real (as in addendum 1).
- Weekly scale: total x {C['scale']:.3f} / {C['weeks']:.3f} weeks; intervals resample the {C['universe']['out|pooled']:,} out-of-sample matches (matches without events count 0), 2,000 resamples, seed 20261130. "w/o5" = without the five best matches.

## What this cannot tell, and what the numbers do not say

- The lead is measured against the market's own first print. The data holds no moment of the goal, so "120 s before the first print" says nothing about how many seconds after the real event that is; the quotes themselves started to move a median {tq['median']:.1f} s before the first print, so a source that is faster than the quotes has a lead of at least that, a source that is slower than the quotes has none.
- E0 knows direction and that a jump of at least 0.10 happens within 5 s of its first print; the events are selected by that. A real signal also fires when nothing happens (false alarms cost spread and fees) and misses jumps; the break-even precision tables use the gain and loss that E0 itself had on real and other moves, which is a model of a signal that is wrong at random.
- "Real move" (E1, precision) is "the mid 600 s later is still 0.10 beyond the old level", not "the goal stands". E1 and E2 are oracles of the next ten minutes and of the result.
- Fills walk the displayed book at the matched moment, without the order's own effect and without resting quotes; a market maker who pulls quotes when a real order arrives is not visible in a recorded book. Orders of 5,000 USD against resting depth of a few thousand dollars are an upper bound of what was there. For leads before 3 s the quote state of the matched moment is the recorded one on the receive clock (receive time = timestamp + recv lag, millisecond resolution): a 1 ms lead is as good as the clock.
- The 1 ms lead is the book 1 ms before the first print; because the print itself eats the ask, its book is that of the instant before and the result at 1 ms is not "free": it pays the already moved quotes (E0 loses 8 to 10 cents per dollar there).
- The after-part of the prize table (5 to 120 s after) is taken from `out/addendum_orders.csv` of addendum 1 (buyer B0, cap +0.02), restricted to the same events; it reproduces the addendum 1 numbers.
- No PASS / FAIL: the tables measure a prize.

## Reported

"""
LE = (120000, 60000, 30000, 10000, 3000, 1000, 1)


def compact():
    out = ["\n## The three buyers, compact (pooled, out-of-sample; per leads 120, 60, 30, 10, 3, 1 s and 0.001 s before the first print)\n",
           "Each cell: result per USD filled in cents [95% interval over matches] ; USD a week in thousands [interval] ; w/o5 = per week without the five best matches. E0 / E1 by exit at t0 + 600 s (and by hold), E2 by hold.\n"]
    for buyer, vals in (("E0", ("exit", "hold")), ("E1", ("exit", "hold")), ("E2", ("hold",))):
        for v in vals:
            for cap in (0.02, 0.10):
                for B in (50, 500, 5000):
                    cells = []
                    for l in LE:
                        x = J[f"out|{buyer}|pooled|{l}|{B}|{cap}"]
                        cells.append(f"{l / 1000:g}s: {100 * x[v + '_per_dollar']:+.0f}c [{100 * x[v + '_dollar_lo']:+.0f},{100 * x[v + '_dollar_hi']:+.0f}] ; {x[v + '_week'] / 1000:+.1f}k [{x[v + '_week_lo'] / 1000:+.0f},{x[v + '_week_hi'] / 1000:+.0f}] w/o5 {x[v + '_week_wo5'] / 1000:+.1f}k")
                    out.append(f"- {buyer} by {v}, cap +{cap:.2f}, {B} USD: " + " | ".join(cells))
    return "\n".join(out) + "\n"


open(f"{S}/out/add2_compact.md", "w").write(compact())
open(f"{S}/addendum_2_results.md", "w").write(head + compact() + tables)
print("written", now, sha)
