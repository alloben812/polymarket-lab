"""Print the coverage table (markdown) from out.json. Usage: python3 -I gen_table.py <repo>"""
import json, sys
from pathlib import Path
R = Path(sys.argv[1])
d = json.load(open(R / "docs/coverage_map_work/out.json"))
TOT = d["_total"]["vol90"]
# NFL moneylines (167 markets, 490.4M) sit in the tape study's 'other' bucket (family merge rule); move them for the map
d["NFL winner"]["mk90"] = d["NFL winner"].get("mk90", 0) + 167
d["NFL winner"]["vol90"] = d["NFL winner"].get("vol90", 0) + 490363549
d["other"]["mk90"] -= 167
d["other"]["vol90"] -= 490363549
E = json.load(open(R / "docs/coverage_map_work/earlier.json"))
rows = [(g, o) for g, o in d.items() if not g.startswith("_") and g != "(never traded, no slug)"]
rows.sort(key=lambda x: -x[1].get("vol90", 0))
print("| group | markets 90 d | volume 90 d, M USD (share) | books 20-29 Nov: markets traded / repricings a week / real-time rule 50 USD at 5 s, USD a week | tapes Sep-Nov: markets analysed (early half) / confirmed events | earlier studies (mechanism: result, audit) | time-gap status |")
print("|---|---|---|---|---|---|---|")
for g, o in rows:
    e = E.get(g, ["-", "-"])
    v = o.get("vol90", 0)
    print(f"| {g} | {int(o.get('mk90',0)):,} | {v/1e6:,.0f} ({100*v/TOT:.1f}%) | {int(o.get('b_traded',0)):,} / {o.get('b_events_wk',0):,.0f} / {o.get('b_rt50_5',0):+,.0f} | "
          f"{int(o.get('t_markets',0)):,} ({int(o.get('t_early_mk',0))}) / {int(o.get('t_conf',0))} | {e[0]} | {e[1]} |")
