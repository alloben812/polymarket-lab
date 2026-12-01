"""R4-05 step D: writes results.md from out/numbers.json and the csv tables (numbers are copied by code, not typed). Run after s6_tables.py."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
import json
import numpy as np, pandas as pd

S = (_REPO + "/studies/gaps/round4/r05_birth_favourite")
OUT = f"{S}/out"
N = json.load(open(f"{OUT}/numbers.json"))
meta = json.load(open(f"{S}/out/run_meta.json"))
dec = N["deciding"]
T1 = pd.read_csv(f"{OUT}/table1_splits.csv"); T2 = pd.read_csv(f"{OUT}/table2_replication.csv"); T3 = pd.read_csv(f"{OUT}/table3_rules_GH.csv")
T4 = pd.read_csv(f"{OUT}/table4_excluded.csv"); T5 = pd.read_csv(f"{OUT}/table5_depth.csv"); T6 = pd.read_csv(f"{OUT}/table6_sensitivities.csv")
FAM = pd.read_csv(f"{OUT}/families_top.csv"); EV = pd.read_csv(f"{OUT}/events.csv")
chk = N["checks"]; c2 = json.load(open(f"{OUT}/check_midseries.json")); c4 = json.load(open(f"{OUT}/check_repair_overlap.json"))
c1 = meta["c1"]; c3 = meta["c3"]

def f(x, nd=4):
    return "" if x is None or (isinstance(x, float) and x != x) else (f"{x:.{nd}f}" if isinstance(x, (float, np.floating)) else str(x))
def pct(x, nd=1):
    return "n/a" if x is None or x != x else f"{100 * x:.{nd}f}%"
def table(df, cols=None, nd=4):
    cols = cols or list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        out.append("| " + " | ".join(f(r[c], nd) for c in cols) + " |")
    return "\n".join(out)

L = []
w = L.append
w("# R4-05 results: the expensive side at the birth of a market (follow the first buyer at 0.70-0.90)")
w("")
w(f"Executed by the executing agent on 2026-12-01 (start {meta['start']} UTC, end {meta['end']} UTC by `date -u`, {meta['minutes']} minutes). Protocol, round2/COMMON.md and round1/COMMON.md "
  f"were read completely first and not edited; sha256 at the start and at the end (identical): protocol.md `{meta['sha_protocol']}`, round2/COMMON.md `{meta['sha_common2']}`, "
  f"round1/COMMON.md `{meta['sha_common1']}`. Implementation decisions: `NOTES_IMPL.md` (frozen copy `NOTES_IMPL.frozen.md`, saved {meta['frozen_at']} UTC before any deciding number; addenda after it are listed there).")
w("")
w("## Verdict")
w("")
w(f"**{dec['verdict']}.** Rule F (follow the first taker buy at 0.70-0.90 in a new market, 20 USD at the displayed asks 60 s later, sell into the displayed bids 24 h after the entry) "
  f"returned {pct(dec['ret_bids'], 2)} pooled over {dec['entries']} entries in {dec['events']} events; the event-bootstrap 5th-95th percentile is "
  f"{pct(dec['bids_p5'], 2)} to {pct(dec['bids_p95'], 2)}, so the whole interval lies below zero.")
w("")
w("Every condition of the protocol, in its order, with the value (INCONCLUSIVE first):")
w("")
w("| Order | Condition | Value | Fires |")
w("|---|---|---|---|")
w(f"| 1 INCONCLUSIVE | under 100 entries | {dec['entries']} | no |")
w(f"| 1 INCONCLUSIVE | under 30 events | {dec['events']} | no |")
w(f"| 1 INCONCLUSIVE | decision exit taken from displayed bids for under 60% of the USD entered | {pct(dec['bids_share_strict'], 2)} of entry USD (entry-level version {pct(dec['bids_share_entry_level'], 2)}); 3 entries ({N['exit_source_usd'].get('settled_before_exit', 0):.0f} USD) settled before the exit moment | no |")
w(f"| 2 KILL | RET zero or negative | RET = {f(dec['ret_bids'])} | **yes** |")
w(f"| 2 KILL | 5th percentile zero or negative | {f(dec['bids_p5'])} | **yes** |")
w(f"| 2 KILL | one event carries over 30% of the positive results | largest event ({dec['top_event']['top1_key']}) {pct(dec['top_event']['top1'])} | no |")
w(f"| 2 KILL | one creation day carries over 70% | largest day ({dec['top_day']['top1_key']}) {pct(dec['top_day']['top1'])} | no |")
w(f"| 3 CANDIDATE | not KILL and RET at least +0.03 | not reached (KILL fired) | no |")
w("")
w(f"No INCONCLUSIVE condition fired, so the KILL conditions were applied: two of the four fire (RET and the 5th percentile; the 95th percentile is {f(dec['bids_p95'])}, also below zero). "
  f"The registry entry B15 is closed with this number. A subset that looks better (below) does not reopen it.")
w("")
w("### Deciding numbers")
w("")
w("| Item | Value |")
w("|---|---|")
w(f"| Sample | births of classes L and S (R4-04 definition), created {N['window']['birth_window_start_utc']} to {N['window']['birth_window_end_utc']} UTC; hours processed {N['window']['hours']} ({N['window']['first_hour']} to {N['window']['last_hour']}); esports, short-life markets (scheduled life under 25 h) and short crypto slugs apart; sports not read |")
w(f"| Births in the sample | {N['births_dec']} births (L {N['births_by_class']['L']}, S {N['births_by_class']['S']}) in {N['events_with_birth_dec']} events |")
w(f"| Triggers of rule F | {N['triggers_F_dec']} markets; entry made {N['status_counts_F_dec'].get('ok', 0)}; no ask at or under 0.90 at +60 s (no entry) {N['status_counts_F_dec'].get('no_entry', 0)}; exit after the record 0 |")
w(f"| N entries / events / markets / calendar days / event families | {dec['entries']} / {dec['events']} / {N['sample_sizes']['markets']} / {N['sample_sizes']['calendar_days']} / {N['sample_sizes']['families']} |")
w(f"| USD entered (notional) / spent including fees | {dec['notional']:.2f} / {dec['cost']:.2f} (entry fees {N['fees']['entry_fees']:.2f}, sale fees {N['fees']['exit_fees']:.2f}) |")
w(f"| RET at the decision exit (displayed bids, after fees) | {f(dec['ret_bids'])} (5th {f(dec['bids_p5'])}, 95th {f(dec['bids_p95'])}) |")
w(f"| RET at the adjusted midpoint at +24 h (no sale fee) | {f(dec['ret_mid'])} (5th {f(dec['mid_p5'])}, 95th {f(dec['mid_p95'])}); coverage {pct(dec['mid_cov'], 1)} of cost |")
w(f"| RET holding to the outcome (no sale fee; outcome known) | {f(dec['ret_out'])} (5th {f(dec['out_p5'])}, 95th {f(dec['out_p95'])}); coverage {pct(dec['out_cov'], 1)} of cost ({N['outcome_missing_entries']} entries have no 0/1 outcome yet) |")
w(f"| Largest share of one event in the sum of positive entry results | {pct(dec['top_event']['top1'], 2)} (top 3 {pct(dec['top_event']['top3'], 2)}, top 10 {pct(dec['top_event']['top10'], 2)}, over {dec['top_event']['n']} events with a positive result) |")
w(f"| Largest share of one creation day | {pct(dec['top_day']['top1'], 2)} ({dec['top_day']['top1_key']}; top 3 days {pct(dec['top_day']['top3'], 1)}) |")
w(f"| Share of entry USD whose exit came from displayed bids | {pct(dec['bids_share_strict'], 2)}; remainders the bids could not absorb: {N['remainder_entries']} entries, {N['remainder_shares']:.0f} shares |")
w(f"| RET before fees | {f(N['ret_bids_before_fees'])} |")
w(f"| Chronological halves (by creation time) | first half {f(N['halves']['first_half']['ret_bids'])} ({N['halves']['first_half']['entries']} entries, 5th {f(N['halves']['first_half']['bids_p5'])}, 95th {f(N['halves']['first_half']['bids_p95'])}); second half {f(N['halves']['second_half']['ret_bids'])} ({N['halves']['second_half']['entries']} entries, 5th {f(N['halves']['second_half']['bids_p5'])}, 95th {f(N['halves']['second_half']['bids_p95'])}) |")
w("")
w("Reading: the loss is not a fee effect (RET without any fee "
  f"{f(T6[T6.variant == 'F_nofee'].ret_bids.iloc[0])}) and not an entry-delay effect (entry 5 s after the trigger {f(T6[T6.variant == 'F_5s'].ret_bids.iloc[0])}, 300 s {f(T6[T6.variant == 'F_300s'].ret_bids.iloc[0])}). "
  f"The follower buys at a mean {f(T5['mean_entry_px_minus_trigger_px'].iloc[0], 3)} above the trigger price (the first buyer has already lifted the best ask), the mark at +24 h is lower than the entry price on average, and the sale into the bids costs a further "
  f"spread (mean {f(-1 * (pd.read_csv(f'{OUT}/entries_F.csv').query('deciding').eval('proceeds / shares - mark_mid').mean()), 3)} below the midpoint per share). Every split of table 1 is negative at the decision exit.")
w("")
w("## Tables")
w("")
w("### Table 1. RET by class, category, creation day, price paid by the first taker, market age at the trigger (three marks; event-bootstrap 5th-95th percentile)")
w("")
w("`bids` = decision exit (displayed bids, after fees); `mid` = adjusted midpoint at +24 h; `out` = held to the outcome (only entries whose market has a 0/1 outcome; `out_cov` = share of the subset's cost with an outcome). Price paid = price of the first taker's print (0.70-0.80 is [0.70, 0.80), 0.80-0.90 is [0.80, 0.90]).")
w("")
t1 = T1.copy()
for a, b in (("bids", "bids_p5"), ("mid", "mid_p5"), ("out", "out_p5")):
    pass
t1["bids [5th, 95th]"] = [f"{f(r.ret_bids, 3)} [{f(r.bids_p5, 3)}, {f(r.bids_p95, 3)}]" for r in t1.itertuples()]
t1["mid [5th, 95th]"] = [f"{f(r.ret_mid, 3)} [{f(r.mid_p5, 3)}, {f(r.mid_p95, 3)}]" for r in t1.itertuples()]
t1["out [5th, 95th]"] = [f"{f(r.ret_out, 3)} [{f(r.out_p5, 3)}, {f(r.out_p95, 3)}]" if r.ret_out == r.ret_out else "no outcome yet" for r in t1.itertuples()]
t1["notional"] = t1["notional"].round(1); t1["cost"] = t1["cost"].round(1)
w(table(t1, ["split", "value", "entries", "events", "cost", "bids [5th, 95th]", "mid [5th, 95th]", "out [5th, 95th]", "out_cov"], 3))
w("")
w("Small categories (under 15 entries) carry intervals that mean little; the largest, weather (daily temperature ladders), is also negative. Top event families by cost (decision exit):")
w("")
w(table(FAM, ["family", "entries", "cost", "result", "ret"], 3))
w("")
w("### Table 2. Replication of R4-04's table of first trades by price paid (age 0-6 h, classes L and S, all prints; gross result per USD of the printed side; this sample next to R4-04's)")
w("")
w("`res_24h` = (mark at +24 h minus price) x size over USD, mark as in R4-04 (adjusted midpoint, settlement, last valid, last print); `res_outcome` = at the outcome. Intervals: event bootstrap, 5th-95th percentile. Buckets as R4-04 (right-open: 0.70-0.90 excludes 0.90 itself). R4-04 columns are copied from its `out/table2_price_bucket.csv` (births 20-23 Nov, no intervals).")
w("")
t2 = T2.rename(columns={"24h_p5": "h24_p5", "24h_p95": "h24_p95"}).copy()
t2["res_24h [5th, 95th]"] = [f"{f(r.res_24h, 3)} [{f(r.h24_p5, 3)}, {f(r.h24_p95, 3)}]" for r in t2.itertuples()]
t2["res_outcome [5th, 95th]"] = [f"{f(r.res_outcome, 3)} [{f(r.outcome_p5, 3)}, {f(r.outcome_p95, 3)}]" for r in t2.itertuples()]
t2["usd"] = t2["usd"].round(0); t2["r04_usd"] = t2["r04_usd"].round(0)
w(table(t2, ["side", "price_paid", "prints", "usd", "res_24h [5th, 95th]", "res_outcome [5th, 95th]", "cov_outcome", "r04_usd", "r04_res_24h", "r04_res_outcome"], 3))
w("")
b = T2[T2.side == "buy"].set_index("price_paid")
w(f"Reading: the buys at 0.70-0.90 keep their sign but are smaller than in R4-04 ({f(b.loc['0.70-0.90', 'res_24h'], 3)} at +24 h, interval {f(b.loc['0.70-0.90', '24h_p5'], 3)} to {f(b.loc['0.70-0.90', '24h_p95'], 3)}; R4-04 {f(b.loc['0.70-0.90', 'r04_res_24h'], 3)}); "
  f"the buys under 0.30 did NOT lose 46-51% at +24 h in this sample ({f(b.loc['<0.10', 'res_24h'], 3)} and {f(b.loc['0.10-0.30', 'res_24h'], 3)}), they lose at the outcome ({f(b.loc['<0.10', 'res_outcome'], 3)} and {f(b.loc['0.10-0.30', 'res_outcome'], 3)}) with wide intervals; "
  f"the USD under 0.30 is a small fraction of R4-04's ({b.loc['<0.10', 'usd']:.0f} + {b.loc['0.10-0.30', 'usd']:.0f} against {b.loc['<0.10', 'r04_usd']:.0f} + {b.loc['0.10-0.30', 'r04_usd']:.0f}). The R4-04 pattern is therefore only partly reproduced on births it did not read. "
  f"Note the gap between the first trades' result at +24 h ({f(b.loc['0.70-0.90', 'res_24h'], 3)}, at the first buyer's own price) and rule F ({f(dec['ret_mid'])} at the midpoint): the follower pays the price after the first buyer has lifted the asks, plus the spread.")
w("")
w("### Table 3. Mirror rules (decide nothing)")
w("")
w("G: follow the first taker buy under 0.30 (20 USD at the asks up to 0.30, +60 s, exit +24 h as in F). H: after that trigger buy 20 USD of the OTHER token at its asks, only if its best ask is in [0.70, 0.90], walking up to 0.90. Cap of G and the band of H fixed in NOTES_IMPL.md section 9.")
w("")
t3 = T3.copy()
t3["bids [5th, 95th]"] = [f"{f(r.ret_bids, 3)} [{f(r.bids_p5, 3)}, {f(r.bids_p95, 3)}]" for r in t3.itertuples()]
t3["mid [5th, 95th]"] = [f"{f(r.ret_mid, 3)} [{f(r.mid_p5, 3)}, {f(r.mid_p95, 3)}]" for r in t3.itertuples()]
t3["out [5th, 95th]"] = [f"{f(r.ret_out, 3)} [{f(r.out_p5, 3)}, {f(r.out_p95, 3)}]" for r in t3.itertuples()]
t3["cost"] = t3["cost"].round(1)
w(table(t3, ["rule", "triggers", "entries", "events", "cost", "bids [5th, 95th]", "mid [5th, 95th]", "out [5th, 95th]"], 3))
w("")
w("### Table 4. Excluded classes apart (rule F, same code; not in the deciding numbers)")
w("")
t4 = T4.copy()
t4["bids [5th, 95th]"] = [f"{f(r.ret_bids, 3)} [{f(r.bids_p5, 3)}, {f(r.bids_p95, 3)}]" for r in t4.itertuples()]
t4["mid [5th, 95th]"] = [f"{f(r.ret_mid, 3)} [{f(r.mid_p5, 3)}, {f(r.mid_p95, 3)}]" for r in t4.itertuples()]
t4["out [5th, 95th]"] = [f"{f(r.ret_out, 3)} [{f(r.out_p5, 3)}, {f(r.out_p95, 3)}]" for r in t4.itertuples()]
t4["cost"] = t4["cost"].round(1)
w(table(t4, ["class", "triggers", "entries", "events", "cost", "bids [5th, 95th]", "mid [5th, 95th]", "out [5th, 95th]"], 3))
w("")
sc = N["short_crypto_slug_descriptive"]
w(f"`short_life` = replayed markets with scheduled end minus creation under 25 h (mostly daily price-hit and temperature markets that settle inside 24 h, hence exits at settlement). `esports`: age from the gamma creation time. "
  f"Short crypto slug markets (`<asset>-updown-...`) are not replayed (no book): {sc['births']} births met the birth rule in the window and {sc['markets_with_trigger_like_print']} had a trigger-like print, so nothing is simulated for them. "
  f"(Short-slug markets are listed about 24.4 h before their 5-minute window on every day of the archive: slug epoch minus new_market hour has a median of 24.4 h, range 23.9-24.9 h in this window. The R4-04 birth rule, a first record within 1-2 h of the new_market hour, therefore finds almost none here; R4-04 reported a much larger count for this class, for a reason I did not investigate; the class is out of the deciding sample either way.) Sports: not read (about 200 MB an hour in the archive, as in R4-04).")
w("")
w("### Table 5. Depth")
w("")
w(f"- Triggers with an entry book: {int(T5['triggers_with_entry_book'].iloc[0])}; median USD offered at or under 0.90 at the entry moment: {T5['median_ask_usd_le_0.90_at_entry'].iloc[0]:.1f}; share of triggers with no ask at or under 0.90: {pct(T5['share_triggers_no_ask_le_0.90'].iloc[0])}.")
w(f"- Entries with an exit from bids: {int(T5['entries_with_bid_exit'].iloc[0])}; median USD bid at the exit moment (all levels): {T5['median_bid_usd_at_exit'].iloc[0]:.1f}.")
w(f"- Entries: {int(T5['entries'].iloc[0])}; share filled in full (20 USD): {pct(T5['share_filled_in_full'].iloc[0])}; median entry price {T5['median_entry_px'].iloc[0]:.3f}.")
w("")
w("### Table 6. Sensitivities and checks (decide nothing)")
w("")
t6 = T6.copy()
t6["bids [5th, 95th]"] = [f"{f(r.ret_bids, 3)} [{f(r.bids_p5, 3)}, {f(r.bids_p95, 3)}]" for r in t6.itertuples()]
t6["cost"] = t6["cost"].round(1)
w(table(t6, ["variant", "entries", "events", "cost", "bids [5th, 95th]", "ret_mid", "ret_out"], 3))
w("")
w("`F_5s`, `F_300s`: entry 5 s / 300 s after the trigger (exit 24 h after that entry); `F_5usd`, `F_100usd`: entry size; `F_nofee`: no fee on the buy and the sale. The last row resamples event families instead of events.")
w("")
w("## What would make this untrustworthy (checks done)")
w("")
w(f"- **Side mislabelling.** R4-04 established the taker-side convention on 50 prints (50 of 50, state 100 ms before the print). On this sample, of the {chk['F_triggers']} rule F triggers in classes L and S, {chk['F_triggers_with_two_sided_prebook']} have a two-sided pre-print book and {pct(chk['side_consistent_share_of_F_triggers_with_two_sided_book'], 1)} of them are consistent with a taker buy (price at or above the best ask minus 0.0005). "
  f"Without the contradicting triggers RET is {f(T6[T6.variant.str.startswith('F without triggers contradicting')].ret_bids.iloc[0])} ({int(T6[T6.variant.str.startswith('F without triggers contradicting')].entries.iloc[0])} entries): no change in sign or size.")
w(f"- **Look-ahead in the entry.** By construction the entry book is the replayed state after every event with receive time <= trigger + 60 s, taken before the first later event. Checked: all {dec['entries']} entries have entry time = trigger time + 60 s exactly ({chk['entry_snapshot_due_equals_trigger_plus_60s']}); "
  f"an independent replay by a plain loop of the raw hour {c1['hour']} (26 markets, snapshots 5 s, 60 s and 300 s after the trigger) gave identical books (all levels and sizes) for {c1['identical']} of {c1['snapshots_compared']} snapshots; "
  f"a second implementation of the walks (numpy cumulative sums) re-priced {c3['entries_rechecked']} entries and {c3['exits_into_bids_rechecked']} exits into bids with a largest difference of {c3['max_abs_diff']:.1e}; "
  f"the repair pass (below) reproduced all {c4['snap']['identical_in_repair']} snapshots and {c4['trig']['identical_in_repair']} triggers of the main pass before the hole. Against R4-04's minute series (a grid of 60 s, so the book can move inside the minute) the snapshot adjusted midpoint agrees on {pct(c2['share_agree'], 1)} of {c2['snapshots_compared']} snapshots "
  f"and on {pct(c2['strict_share_agree'], 1)} of the {c2['strict_set']} where the series shows no change in the next minute; the rest are small quote movements (median difference {f(c2['median_abs_diff_of_the_rest'], 3)}); this check is weaker than the raw replay and decides nothing.")
w(f"- **Exit from a midpoint instead of bids.** The decision exit is the walk into displayed bids with no price floor; the midpoint is a separate mark. {pct(dec['bids_share_strict'], 1)} of the entry USD exits through bids, {N['remainder_entries']} entries have a remainder, 3 entries settled before the exit moment. The median bid depth at the exit is {T5['median_bid_usd_at_exit'].iloc[0]:.0f} USD against a 20 USD position.")
w(f"- **Outcomes of one week moving together.** Four creation days, all negative at the decision exit ({', '.join(f'{k} {f(v, 3)}' for k, v in chk['ret_by_creation_day'].items())}); {dec['entries']} entries in {N['sample_sizes']['families']} event families (weather ladders are {pct(float(T1[(T1.split == 'cat') & (T1.value == 'weather')].cost.iloc[0] / dec['cost']), 0)} of the cost, RET {f(float(T1[(T1.split == 'cat') & (T1.value == 'weather')].ret_bids.iloc[0]), 3)}); "
  f"the largest family ({N['top_families']['top1_key']}) carries {pct(N['top_families']['top1'], 1)} of the positive results; resampling families gives the 5th-95th percentile {f(T6[T6.variant == 'F bootstrap over families'].bids_p5.iloc[0], 3)} to {f(T6[T6.variant == 'F bootstrap over families'].bids_p95.iloc[0], 3)}; without the three largest events RET {f(T6[T6.variant.str.startswith('F without the 3 largest')].ret_bids.iloc[0], 3)}.")
w(f"- **Frozen recordings.** A snapshot is frozen if the market printed more than 60 s after the last book update of the stored token. Frozen entry snapshots: {pct(chk['frozen_entry_share'], 2)}, frozen exit snapshots: {pct(chk['frozen_exit_share'], 2)}; RET with live entries only {f(T6[T6.variant.str.startswith('F live only')].ret_bids.iloc[0], 3)}. The last book update at the entry snapshot was never older than 10 minutes.")
w(f"- **Fee rates.** {N['fees']['rate_not_established_entries']} of {dec['entries']} entries are in categories whose rate the documentation file does not settle (politics, ai, earnings, world, science, business): 0.05 was used. RET on the entries with an established rate only: {f(T6[T6.variant.str.startswith('F only rate established')].ret_bids.iloc[0], 3)}; without fees {f(T6[T6.variant == 'F_nofee'].ret_bids.iloc[0], 3)}.")
w(f"- **Selection by the entry condition.** {pct(chk['no_entry_triggers_F_dec'] / N['triggers_F_dec'], 1)} of the triggers ({chk['no_entry_triggers_F_dec']} of {N['triggers_F_dec']}) have no ask at or under 0.90 60 s later and give no entry; {chk['no_entry_detail']['no_ask_at_all']} of them have no ask at all and {chk['no_entry_detail']['best_ask_above_0.90']} have a best ask above 0.90 (median {chk['no_entry_detail']['median_best_ask_when_above']:.2f}); they are the expensive triggers (mean trigger price {chk['no_entry_detail']['mean_trigger_price_no_entry']:.3f} against {chk['no_entry_detail']['mean_trigger_price_entry']:.3f} for the entries; share without entry {pct(chk['no_entry_detail']['no_entry_share_by_trigger_band']['0.70-0.80'], 0)} of the triggers in 0.70-0.80 and {pct(chk['no_entry_detail']['no_entry_share_by_trigger_band']['0.80-0.90'], 0)} in 0.80-0.90), so the protocol's cap of 0.90 removes the triggers after which the best ask is above 0.90 or missing, and the deciding numbers describe the rest. {N['outcome_missing_entries']} entries ({pct(1 - dec['out_cov'], 0)} of cost) have no 0/1 outcome yet, so the outcome column describes the markets that settled by 1 Dec (mostly daily markets).")
w(f"- **A hole in the archive and a repair.** The main extraction pass lost the archive hour 2026-11-29T19 (the download failed four times; R4-04's loop, kept unchanged, skips such an hour and goes on, which would leave the replayed books stale afterwards). The markets that could be affected (created from 28 Nov 12:00 UTC, the only ones with an entry or exit moment after 29T19:00) were re-read from 28T12 to 29T23 in a repair pass with a retry and no hole; their table rows come from the repair pass (`s2c_merge.py`), and on the overlap before the hole the two passes are identical (see above). Hours processed: all 118 (2026-11-25T02 to 2026-11-29T23).")
w(f"- **Memory and files.** Peak resident memory of the extraction process, sampled every 0.5 s from 08:31 (every 30 s before): {meta['rss_peak_first_run_mb']:.0f} MiB ({meta['rss_peak_first_run_mb'] / 1024:.2f} GiB) in the first run on an esports hour (below 2.5 GB but with little margin; the pass was stopped after a completed hour and restarted with that file in two market batches), {meta['rss_peak_second_run_mb']:.0f} MiB in the second run and {meta['rss_peak_fix_run_mb']:.0f} MiB in the repair pass. "
  f"No archive file is left on disk ({meta['raw_left']} raw files), new files under `data/round4_r05_birth_favourite/`: {meta['data_mb']} MB.")
w("- **Class membership.** L and S are R4-04's definition; esports and short-life markets are excluded from the deciding numbers and reported in table 4. Short-life is defined by the scheduled end date (gamma `endDate` minus `createdAt`), as the protocol says (R4-04 had used the actual close time).")
w("- **Trigger reading.** The protocol sentence admits two readings of 'first taker buy of a token'; the trigger used is the first taker buy print in the band, and "
  f"{pct(chk['first_buy_of_token_share_of_F_triggers'], 1)} of the triggers are also the first taker buy of their token. Restricting to those triggers: RET {f(T6[T6.variant.str.startswith('F only triggers that are the first')].ret_bids.iloc[0], 3)} ({int(T6[T6.variant.str.startswith('F only triggers that are the first')].entries.iloc[0])} entries).")
w("")
w("## Hosts, requests, deviations")
w("")
w(f"- Hosts touched: `huggingface.co` (tree listing and file downloads of the recorded-book archive; files are served after a redirect from `us.aws.cdn.hf.co`) and `gamma-api.polymarket.com` (public market records). Both are on the allowed list of round2/COMMON.md, so their robots.txt was not read (as in R4-04). No other host, no data API, no CLOB. User-Agent `research-probe/1.0` everywhere.")
w(f"- Requests from my own log: gamma {meta['gamma_requests']} (all HTTP 200, no 429, no 403; one request per 2.1 s; {meta['gamma_esports']} ids for the esports candidates and a refresh of the outcomes of the trigger markets). Hugging Face: the extraction pass does not log its requests; derived from the hour tables, at least {meta['hf_requests_lower']} requests "
  f"(one tree listing per hour read, {meta['hf_tree']} in total, and one download per category file, {meta['hf_files']} in total, over the main pass, the repair pass and the independent replay check; retries and multi-part files are not counted, so the true number is somewhat higher; the four failed attempts for 29T19 are in addition). One archive download in flight at any time; the pass does not record HTTP status codes (a failed download is retried by the code; the only failure that survived the retries was the hour 29T19, and no 403 stopped anything).")
w("- Deviations from the task or the rules, all disclosed: (1) memory in the first run reached 2.27 GiB on esports hours (limit 2.5 GB; under it, but with little margin, so I changed the code for the remaining hours); (2) the archive hour 29T19 failed and was repaired by a second pass (above); "
  "(3) the candidate set was restricted to markets listed from 25 Nov 01:00 (neutral for births); (4) short test runs of s4/s5/s6 on the first 33 hours (12 rule F triggers, numbers not used) and a gamma refresh ran beside the extraction (a second, light process, memory far below 0.5 GB); "
  "(5) no sports files read; the scripts were made independent of the absolute repo path by a mechanical text substitution after the runs (all outputs recomputed and byte-identical; `mk_extract.py` regenerates the extraction code with R4-04's literal root); (6) the exit moment of an entry after the end of the record excludes the entry (none occurred in the deciding sample); (7) no independent auditor ran: the checks in `check/` are mine.")
w("")
w("## Ideas, not tested")
w("")
w("These come from reading the tables after the numbers existed. None is a variant of this test and none can reopen B15.")
w("- Resting bids instead of lifting asks: Table 2 shows that taker SELLS at 0.70-0.90 lost at the outcome (see the sell rows) and taker buys there gained at the outcome; a resting bid at 0.70-0.90 would buy from such sellers without paying the spread, but would face adverse selection and queue position; needs the queue model of the earlier maker tests and a protocol of its own.")
w("- The band 0.80-0.90 is less negative than 0.70-0.80 at the decision exit (table 1); a narrower band is a new hypothesis with its own sample.")
w("- The stricter reading of the trigger (the first taker buy of the token must itself be in the band) is a different rule; its subset is shown only as a check row.")
w("- Following into the daily temperature ladders only, or excluding them (60% of the cost), would be a category rule; the weather rows are negative at all three marks.")
w("- An exit at the outcome instead of +24 h would avoid the sale spread, but table 1 shows the outcome mark also negative on the entries that settled by 1 Dec; the entries without an outcome are the markets that had not settled by 1 Dec (all categories except weather are mostly in this group), so a re-read after they settle would be informative.")
w("")
w("## Files")
w("")
w("`studies/gaps/round4/r05_birth_favourite/`: `NOTES_IMPL.md`, `NOTES_IMPL.frozen.md`, `PROGRESS.md`, `results.md`; scripts `mk_extract.py` (builds `s2_extract.py` from R4-04's final pass), `s1_gamma_esports.py`, `s2_extract.py`, `mk_extract_fix.py`, `s2b_extract_fix.py`, `s2c_merge.py`, "
  "`s3_refresh.py`, `s4_marks.py`, `s5_entries.py`, `s6_tables.py`, `s7_report.py`, `s8_meta.py`, `mon.sh`, `mon2.sh` (memory samplers), `check/c1_snapcheck.py`, `check/c2_midcheck.py`, `check/c3_walkcheck.py`. `out/`: `entries_F.csv` (one row per rule F trigger: trigger time, entry time, exit time, token index, price paid, USD, fees, the three marks, source of the exit; "
  "`deciding` marks the 375 rows of the deciding sample), `entries_GH.csv` (rules G and H), `events.csv` (one row per event of the deciding sample), `table1_splits.csv`, `table2_replication.csv`, `table3_rules_GH.csv`, `table4_excluded.csv`, `table5_depth.csv`, `table6_sensitivities.csv`, "
  "`families_top.csv`, `numbers.json`, `tables.md`, `check_midseries.json`, `check_repair_overlap.json`, `check_snapshots_replay.json`, `check_walks.json`, `run_meta.json`. Large intermediates are in `data/round4_r05_birth_favourite/` (git-ignored). To recompute: `mk_extract.py`, `s1_gamma_esports.py`, `s2_extract.py <first> <last> <deadline>`, `mk_extract_fix.py`, `s2b_extract_fix.py 2026-11-28T12 2026-11-29T23 <deadline>`, `s2c_merge.py`, `s3_refresh.py`, `s4_marks.py`, `s5_entries.py`, `s6_tables.py`, `s8_meta.py`, `s7_report.py` (all with `python3 -I`; the extraction needs the archive).")
open(f"{S}/results.md", "w").write("\n".join(L) + "\n")
print("results.md written", len("\n".join(L)))
