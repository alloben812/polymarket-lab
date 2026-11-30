"""Markdown tables from summary.json and the analysis CSVs (pasted into results.md).
usage: python3 -I report.py <summary.json> <analysis_dir> <out_md>"""
import sys, json
import pandas as pd

S = json.load(open(sys.argv[1])); AD = sys.argv[2]; out = open(sys.argv[3], "w")


def f(x, nd=0):
    if x is None or (isinstance(x, float) and x != x):
        return "-"
    return f"{x:,.{nd}f}"


def cell_table(cells, title):
    out.write(f"\n{title}\n\n| D s | B USD | valuation | events | filled | games filled | total USD | USD a week | 95% interval, USD a week | best game share | without top 3 | 1st half | 2nd half |\n")
    out.write("|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
    for c in cells:
        out.write(f"| {c['D']} | {c['B']} | {c['valuation']} | {c['events']} | {c['filled']} | {c['filled_games']} | {f(c['total_usd'])} | "
                  f"{f(c['usd_per_week'])} | [{f(c.get('ci_low_week'))}, {f(c.get('ci_high_week'))}] | "
                  f"{f(c['top_game_share'], 2) if c['top_game_share'] is not None else 'n/a (total <= 0)'} | {f(c['without_top3_usd'])} | "
                  f"{f(c['first_half_usd'])} | {f(c['second_half_usd'])} |\n")


cell_table(S["cells"], "### The 30 cells (primary events, out-of-sample)")
sec = S["secondary"]
cell_table(sec["alltimes"], "### Secondary: events of all times (hours stitched)")
cell_table(sec["fade"], "### Secondary: fade control (same events, opposite side)")
for k, t in (("bought_le_050", "bought side priced at or below 0.50"), ("bought_gt_050", "bought side priced above 0.50"),
             ("dir_up", "direction up (buy the token)"), ("dir_down", "direction down (buy the other outcome)"),
             ("regular_season", "regular-season games"), ("preseason", "pre-season games")):
    cell_table(sec[k], f"### Secondary: {t}, D = 5 s")
out.write("\n### Secondary: fill rate and P&L at an assumed full fill (D = 5 s)\n\n| budget, valuation | events | fill rate | full-fill total USD | of it filled events | of it unfilled events | per filled event | per unfilled event |\n|---|---|---|---|---|---|---|---|\n")
for k, v in sec["full_fill"].items():
    out.write(f"| {k} | {v['events']} | {f(v['fill_rate'], 3)} | {f(v['full_fill_total'])} | {f(v['full_fill_total_filled_events'])} | "
              f"{f(v['full_fill_total_unfilled_events'])} | {f(v['per_event_filled'], 2)} | {f(v['per_event_unfilled'], 2)} |\n")
pdy = pd.read_csv(f"{AD}/perday.csv")
out.write("\n### Per day (decision cell: D = 5 s, B = 50 USD, V_exit10; day = UTC date of the scheduled start)\n\n| day | games | events | filled | USD |\n|---|---|---|---|---|\n")
for r in pdy.itertuples():
    out.write(f"| {r.day} | {r.games} | {r.events} | {int(r.filled)} | {f(r.usd, 1)} |\n")
pg = pd.read_csv(f"{AD}/pergame.csv")
for title, part in (("Ten best games", pg.sort_values("usd", ascending=False).head(10)), ("Ten worst games", pg.sort_values("usd").head(10))):
    out.write(f"\n### {title} (decision cell)\n\n| game | start UTC | pre-season | events | filled | USD | market volume USD |\n|---|---|---|---|---|---|---|\n")
    for r in part.itertuples():
        out.write(f"| {r.game_key} | {str(r.start)[:16]} | {r.pre} | {r.events} | {int(r.filled)} | {f(r.usd, 1)} | {f(r.volume)} |\n")
out.close()
print("ok")
