"""Step 5: markdown tables from out/families.json. Usage: python3 -I s5_tables.py <out_dir>"""
import json, os, sys

OUT = sys.argv[1]
F = json.load(open(os.path.join(OUT, "families.json")))
S = json.load(open(os.path.join(OUT, "summary.json")))


def n(x, d=0):
    if x is None:
        return "-"
    return f"{x:,.{d}f}"


def pct(x):
    return "-" if x is None else f"{100 * x:.0f}%"


L = []
L.append("### Table A. Stale money taken by real takers, by delay after the repricing (today's fees, USD)\n")
L.append("Sorted by stale profit taken 5 s or more after t0. Markets = analysed / in family (90 days). Events = confirmed / reverted. "
         "Buckets are profit after fee of prints that bought the right side at least 2c under the level 10 minutes later. "
         "trunc = tapes cut to their newest 4,000 rows. * = fewer than 10 markets: barely measured, not a finding of nothing.\n")
L.append("| # | family | markets | trunc | events c/r | ev/wk | 0-1 s | 1-2 s | 2-5 s | 5-10 s | 10-30 s | 30-120 s | 120-600 s | 1st 1 s | 1st 2 s | after 5 s /wk | early / late after 5 s | top cluster | wallets | top-3 share | top-3 median dt |")
L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(F, 1):
    b = r["stale_profit_by_bucket"]
    L.append(f"| {i} | {r['family']}{' *' if r['markets'] < 10 else ''} | {r['markets']} / {n(r['markets_in_family'])} | {r['markets_truncated']} | {r['confirmed']} / {r['reverted']} | "
             f"{n(r['events_per_week'], 1)} | " + " | ".join(n(b[k]) for k in b) +
             f" | {pct(r['share_first_1s'])} | {pct(r['share_first_2s'])} | {n(r['stale_profit_after5s_per_week'], 1)} | "
             f"{n(r['stale_profit_after5s_early'])} / {n(r['stale_profit_after5s_late'])} | {pct(r['after5s_top_cluster_share'])} | {r['wallets']} | "
             f"{pct(r['top3_share'])} | {n(r['top3_median_dt'])} |")
L.append("")
for B in (50, 20):
    L.append(f"### Table B{1 if B == 50 else 2}. What a {B} USD taker order could take, USD per week (sample markets), sharing each print with the real taker\n")
    L.append("UB = side and limit from the future (upper bound, confirmed events only). R1 / R2 = real-time rules on all events. "
             "Delay = seconds after the first print of the move, plus the market's taker delay.\n")
    L.append("| family | UB 1 s | UB 2 s | UB 5 s | UB 10 s | UB 30 s | R1 1 s | R1 2 s | R1 5 s | R1 10 s | R1 30 s | R2 1 s | R2 2 s | R2 5 s | R2 10 s | R2 30 s | R1 5 s early / late | R2 5 s early / late | UB 5 s displacing |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in F:
        s = r["sims"]
        cells = []
        for R in ("UB", "R1", "R2"):
            for d in (1, 2, 5, 10, 30):
                cells.append(n(s[f"{R}|{d}|{B}|1"]["per_week"], 2))
        a, c = s[f"R1|5|{B}|1"], s[f"R2|5|{B}|1"]
        L.append(f"| {r['family']} | " + " | ".join(cells) + f" | {n(a['early'], 1)} / {n(a['late'], 1)} | {n(c['early'], 1)} / {n(c['late'], 1)} | "
                 f"{n(s[f'UB|5|{B}|0']['per_week'], 2)} |")
    L.append("")
open(os.path.join(OUT, "tables.md"), "w").write("\n".join(L))
print("ok", len(F))
