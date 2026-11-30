"""Render the families tables for results.md from out/families.json.
usage: python3 -I report.py <out dir>  -> <out>/tables.md
"""
import json, sys

out = sys.argv[1]
R = json.load(open(f"{out}/families.json"))


def f0(x):
    if x is None:
        return "-"
    if abs(x) >= 1000:
        return f"{x:,.0f}"
    if abs(x) >= 10:
        return f"{x:.0f}"
    return f"{x:.1f}"


def pc(x):
    return "-" if x is None else f"{100 * x:.0f}%"


L = []
L.append("### Table A. Markets, repricing events and stale profit standing (protocol reference: mid 10 min later), USD per week\n")
L.append("Sorted by stale profit still standing 5 s after t0. Stale profit = what all stale resting orders would pay after the taker fee "
         "if bought and marked at the reference (upper bound, uses the future).\n")
L.append("| # | family | markets (traded) | events conf / rev / noref | events / wk | clusters | stale@0 s | @1 s | @2 s | @5 s | @30 s | @60 s | gone 1 s | gone 2 s | taken / removed by 5 s (shares) |")
L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(R, 1):
    s = r["stale_profit_standing_per_week"]
    L.append(f"| {i} | {r['family']} | {r.get('markets', 0):,} ({r.get('markets_traded', 0):,}) | {r['confirmed']} / {r['reverted']} / {r['noref']} | "
             f"{f0(r['events_per_week'])} | {r['clusters_confirmed']} | {f0(s['0'])} | {f0(s['1'])} | {f0(s['2'])} | {f0(s['5'])} | {f0(s['30'])} | {f0(s['60'])} | "
             f"{pc(r['share_gone_1s'])} | {pc(r['share_gone_2s'])} | {f0(r.get('taken_by_5s_shares'))} / {f0(r.get('removed_by_5s_shares'))} |")
L.append("")
L.append("### Table B. What one order per event could take (UPPER BOUND, side chosen with the 10-min reference), USD per week\n")
L.append("Delay = seconds after t0, plus the market's taker delay. Early = 20-24 Nov, late = 25-29 Nov (each scaled to a week). "
         "Ref60 = exploratory diagnostic with the reference 60 s after t0.\n")
L.append("| # | family | 20$ @1 | 20$ @2 | 20$ @5 | 20$ @10 | 20$ @30 | 50$ @1 | 50$ @2 | 50$ @5 | 50$ @10 | 50$ @30 | 50$@5 early | 50$@5 late | top cluster share (late) | ref60 50$@5 early / late | slow? |")
L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(R, 1):
    u = r["ub_per_week"]; E = r["parts"].get("early", {}); Lt = r["parts"].get("late", {}); x = r.get("exploratory_ref60", {})
    L.append(f"| {i} | {r['family']} | " + " | ".join(f0(u[f"{S}usd_{d}s"]) for S in (20, 50) for d in (1, 2, 5, 10, 30)) +
             f" | {f0(E.get('ub_per_week', {}).get('50usd_5s'))} | {f0(Lt.get('ub_per_week', {}).get('50usd_5s'))} | {pc(Lt.get('ub50_5s_top_cluster_share'))} | "
             f"{f0(x.get('ub50_5s_per_week_early'))} / {f0(x.get('ub50_5s_per_week_late'))} | {'YES' if r['slow_stale_money'] else 'no'} |")
L.append("")
L.append("### Table C. Real-time follower rule (no future), P&L after fee per week, marked at the mid 10 min later\n")
L.append("Late part (25-29 Nov) with a 95% interval from a bootstrap over clusters; early part point value. n = triggers (filled at 50$, 5 s).\n")
L.append("| # | family | triggers early / late | 50$ @1 late | 50$ @2 late | 50$ @5 late | 50$ @10 late | 50$ @30 late | 20$ @5 late | 50$ @5 early | 50$ @5 filled late | tradable? |")
L.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(R, 1):
    E = r["parts"].get("early", {}); Lt = r["parts"].get("late", {})
    def cell(p, k):
        x = p.get("rt", {}).get(k)
        if not x:
            return "-"
        if x["n_marked"] == 0:
            return "0"
        return f"{f0(x['per_week'])} [{f0(x['ci95'][0])}, {f0(x['ci95'][1])}]"
    def pt(p, k):
        x = p.get("rt", {}).get(k)
        return f0(x["per_week"]) if x else "-"
    nf = Lt.get("rt", {}).get("50usd_5s", {}).get("n_filled", 0) if Lt.get("rt") else 0
    L.append(f"| {i} | {r['family']} | {E.get('triggers', 0)} / {Lt.get('triggers', 0)} | " + " | ".join(cell(Lt, f"50usd_{d}s") for d in (1, 2, 5, 10, 30)) +
             f" | {cell(Lt, '20usd_5s')} | {pt(E, '50usd_5s')} | {nf} | {'YES' if r['tradable'] else 'no'} |")
open(f"{out}/tables.md", "w").write("\n".join(L) + "\n")
print("rows", len(R))
