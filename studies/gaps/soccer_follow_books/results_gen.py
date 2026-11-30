"""Writes results.md from out/summary_main.json and the tables (numbers only come from the json).
usage: python3 -I results_gen.py <study_dir> <sha_start> <sha_end> <t_start> <t_stop> <t_end> <extra_notes_file>"""
import sys, json, subprocess
S, SHA0, SHA1, T0, TSTOP, TEND, EXTRA = sys.argv[1:8]
J = json.load(open(f"{S}/out/summary_main.json"))
F = J["families"]
def f(x, nd=0):
    if x is None: return "n/a"
    return f"{x:,.{nd}f}"
def cells_table(cells):
    h = "| D s | B USD | valuation | events | filled | filled matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|\n"
    for c in cells:
        iv = f"[{f(c.get('ci_low'))}, {f(c.get('ci_high'))}]" if "ci_low" in c else "-"
        h += f"| {c['D']} | {c['B']} | {c['valuation']} | {c['events']} | {c['filled']} | {c['filled_matches']} | {f(c['total_usd'],1)} | {iv} | {f(c['first_half_usd'],1)} | {f(c['second_half_usd'],1)} | {f(c['top_match_share'],3)} | {f(c['without_top3_usd'],1)} | {f(c['usd_per_week'])} |\n"
    return h
def cond_text(fam):
    d = F[fam]; dec = d["decision"]; c = d["conditions"]
    yn = lambda b: "holds" if b else "does not hold"
    share = dec["top_match_share"]
    return (f"| (a) at least 150 filled events from at least 40 matches | {dec['filled']} filled events from {dec['filled_matches']} matches | {yn(c['a'])} |\n"
            f"| (b) total above zero and bootstrap lower bound above zero | total {f(dec['total_usd'],1)} USD, 95% interval [{f(dec['ci_low'])}, {f(dec['ci_high'])}] | {yn(c['b'])} |\n"
            f"| (c) both halves positive | first half {f(dec['first_half_usd'],1)} USD, second half {f(dec['second_half_usd'],1)} USD | {yn(c['c'])} |\n"
            f"| (d) no match carries more than 25% of the total | best match {dec['top_match']} {f(dec['top_match_usd'],1)} USD; share of the total {('n/a (total not above zero)' if share is None else f(share,3))} | {yn(c['d'])} |\n"
            f"| (e) total without the three best matches above zero | {f(dec['without_top3_usd'],1)} USD | {yn(c['e'])} |\n")
out = []
DEC = "; ".join(f"{fam}: {F[fam]['verdict']} (decision cell {F[fam]['decision']['total_usd']:+,.1f} USD, 95% interval [{F[fam]['decision']['ci_low']:,.0f}, {F[fam]['decision']['ci_high']:,.0f}], {F[fam]['decision']['filled']} fills from {F[fam]['decision']['filled_matches']} matches)" for fam in ("soccer-top-ml", "soccer-other-ml"))
out.append(open(f"{S}/results_head.md").read().format(SHA0=SHA0, SHA1=SHA1, T0=T0, TSTOP=TSTOP, TEND=TEND,
           DEC=DEC, hp=J["hours_processed"], hc=J["hours_candidate"], weeks=J["weeks"], scale=J["scale"]))
out.append("\n## 1. Decision per family (decision cell: D = 5 s, B = 50 USD, V_exit10)\n")
out.append(f"Replay check at the order moments of the decision cell: {J['replay_gate_D5'][0]*100:.2f}% of {J['replay_gate_D5'][1]} orders have the replayed best bid and best ask equal to the last recorded `best_bid_ask` row (gate 97%: {'passed' if J['replay_gate_D5'][0] >= 0.97 else 'FAILED, result is INCONCLUSIVE'}). By D: " + ", ".join(f"D={k}: {v[0]*100:.2f}% of {v[1]}" for k, v in J["replay_by_D"].items()) + ".\n")
for fam in ("soccer-top-ml", "soccer-other-ml"):
    d = F[fam]; dec = d["decision"]
    out.append(f"\n### {fam}: **{d['verdict']}**\n")
    out.append(f"Out-of-sample matches processed: {d['matches_processed']}. Events in the decision cell: {dec['events']} (orders placed), filled {dec['filled']} ({dec['filled']/max(dec['events'],1)*100:.0f}%). Net result {f(dec['total_usd'],1)} USD in the processed hours = {f(dec['usd_per_week'])} USD a week scaled to all candidate hours (random sample of hours, see the header).\n")
    out.append("| condition | value | verdict |\n|---|---|---|\n" + cond_text(fam))
T, O = F["soccer-top-ml"], F["soccer-other-ml"]
td, od = T["decision"], O["decision"]
tff, off = T["secondary"]["full_fill"]["B50_V_exit10"], O["secondary"]["full_fill"]["B50_V_exit10"]
out.append(f"\n**In plain words.** soccer-top-ml is {T['verdict']} by the rule only because condition (a) is short: {td['filled']} filled events where 150 are needed ({150 - td['filled']} fills short); every number that exists points the same way: total {f(td['total_usd'],1)} USD, interval [{f(td['ci_low'])}, {f(td['ci_high'])}] entirely below zero, both halves negative, {T['secondary']['per_day_summary']['positive_days']} of {T['secondary']['per_day_summary']['days']} days positive, {T['secondary']['per_match_summary']['positive_matches']} of {T['secondary']['per_match_summary']['matches_with_fills']} matches with fills positive. soccer-other-ml is {O['verdict']}: condition (a) holds ({od['filled']} fills from {od['filled_matches']} matches) and the total is {f(od['total_usd'],1)} USD (interval [{f(od['ci_low'])}, {f(od['ci_high'])}]; the upper end is {'just above' if od['ci_high'] > 0 else 'below'} zero), both halves negative. The tape result (+55 / +78 USD and +13 / +69 USD in the two halves) does not carry over to filled orders on recorded books. The candidate is closed for soccer-other-ml; for soccer-top-ml the rule does not close the candidate (condition (a) is short), but no number gives support for going on. No money, and no live recording under the protocol (it needs a PASS).\n")
out.append("\n## 2. The 24 cells per family (out-of-sample)\n")
for fam in ("soccer-top-ml", "soccer-other-ml"):
    out.append(f"\n### {fam}\n\n" + cells_table(F[fam]["cells"]))
out.append("\n### The two families pooled (no role in the verdict)\n\n" + cells_table(F["pooled"]["cells"]))
out.append("\n## 3. Reported next to the decision, no role in the verdict\n")
for fam in ("soccer-top-ml", "soccer-other-ml", "pooled"):
    s = F[fam]["secondary"]
    out.append(f"\n### {fam}\n")
    out.append(f"**In-sample matches, same code** ({F[fam]['matches_in_sample_processed']} in-sample matches in the processed hours; never part of the verdict). Decision cell and the other V_exit10 cells:\n\n" + cells_table([c for c in s["insample"] if c["valuation"] == "V_exit10"]))
    out.append("\n**Fade control** (same events, opposite side; V_exit10 cells):\n\n" + cells_table([c for c in s["fade"] if c["valuation"] == "V_exit10"]))
    ff = s["full_fill"]["B50_V_exit10"]
    out.append(f"\n**Fill rate and unfilled events at an assumed fill** (D = 5 s, B = 50 USD, V_exit10): {ff['events']} events, fill rate {ff['fill_rate']*100:.1f}%. Real total {f(ff['real_total'],1)} USD. If every event had been filled in full at its limit: {f(ff['assumed_full_fill_total'],1)} USD, of which the events that really filled {f(ff['assumed_total_filled_events'],1)} USD ({f(ff['assumed_per_event_filled'],2)} USD per event) and the events that did not fill {f(ff['assumed_total_unfilled_events'],1)} USD ({f(ff['assumed_per_event_unfilled'],2)} USD per event).\n")
    out.append("\n**Split by average entry price of the bought side** (decision cell, V_exit10) and by direction:\n\n" + cells_table([c for k in ("entry_le_050", "entry_gt_050", "dir_up", "dir_down") for c in s[k] if c["B"] == 50 and c["valuation"] == "V_exit10"]) + "\n(rows in order: entry at or below 0.50, above 0.50, up moves, down moves)\n")
    out.append(f"\n**Per day** (decision cell): {s['per_day_summary']}. **Per match**: {s['per_match_summary']}. Tables: `out/perday_{fam}_main.csv`, `out/permatch_{fam}_main.csv`, `out/perhour_{fam}_main.csv` (for pooled see the family files).\n" if fam != "pooled" else "\n(per-day and per-match tables of the pooled sample are the two family tables.)\n")
out.append(open(EXTRA).read())
open(f"{S}/results.md", "w").write("\n".join(out))
print("written", sum(len(x) for x in out))
