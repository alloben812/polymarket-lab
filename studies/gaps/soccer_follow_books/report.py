"""Markdown tables from out/summary_<tag>.json. usage: python3 -I report.py <study_dir> [tag=main] > out/tables_<tag>.md"""
import sys, json
S = sys.argv[1]; TAG = sys.argv[2] if len(sys.argv) > 2 else "main"
J = json.load(open(f"{S}/out/summary_{TAG}.json"))
def f(x, nd=0):
    if x is None: return "-"
    if isinstance(x, float): return f"{x:,.{nd}f}"
    return f"{x:,}" if isinstance(x, int) else str(x)
def cells_table(cells, ci=True):
    h = "| D s | B USD | valuation | events | filled | fill matches | total USD | 95% interval | first half | second half | top match share | without top 3 | USD/week |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|\n"
    for c in cells:
        iv = f"[{f(c.get('ci_low'))}, {f(c.get('ci_high'))}]" if "ci_low" in c else "-"
        h += f"| {c['D']} | {c['B']} | {c['valuation']} | {c['events']} | {c['filled']} | {c['filled_matches']} | {f(c['total_usd'],1)} | {iv} | {f(c['first_half_usd'],1)} | {f(c['second_half_usd'],1)} | {f(c['top_match_share'],3)} | {f(c['without_top3_usd'],1)} | {f(c['usd_per_week'])} |\n"
    return h
print(f"Hours candidate / processed: {J['hours_candidate']} / {J['hours_processed']}; failed hours: {J['hours_failed']}; weeks {J['weeks']}; scale {J['scale']}\n")
print(f"Replay gate (D=5, order moments): {J['replay_gate_D5']}; by D: {J['replay_by_D']}\n")
for fam, d in J["families"].items():
    print(f"\n## {fam}: {d['verdict']}\n")
    dec = d["decision"]
    print(f"matches processed {d['matches_processed']} (in-sample processed {d['matches_in_sample_processed']})\n")
    print("conditions:", json.dumps(d["conditions"]), "\n")
    print("decision cell:", json.dumps(dec), "\n")
    print("### 24 cells (out-of-sample)\n"); print(cells_table(d["cells"]))
    s = d["secondary"]
    print("### fade control\n"); print(cells_table(s["fade"]))
    print("### in-sample matches, same code\n"); print(cells_table(s["insample"]))
    for k in ("entry_le_050", "entry_gt_050", "dir_up", "dir_down"):
        print(f"### decision-cell split {k}\n"); print(cells_table(s[k]))
    print("### fill vs assumed full fill\n"); print("```\n" + json.dumps(s["full_fill"], indent=1) + "\n```\n")
    print("per day:", json.dumps(s["per_day_summary"]), "\n\nper match:", json.dumps(s["per_match_summary"]), "\n\nchecks:", json.dumps(s["checks"]), "\n")
