"""Markdown tables for CORRECTION.md and docs/coverage-map.md from the old and new out/ files.

usage: python3 -I correction_tables.py <old out dir> <new out dir> <compare json> <out md>
"""
import json, sys

oldd, newd, cmpj, outp = sys.argv[1:5]
So, Sn = json.load(open(f"{oldd}/summary.json")), json.load(open(f"{newd}/summary.json"))
Fo = {r["family"]: r for r in json.load(open(f"{oldd}/families.json"))}
Fn = {r["family"]: r for r in json.load(open(f"{newd}/families.json"))}
Xo, Xn = json.load(open(f"{oldd}/extension.json")), json.load(open(f"{newd}/extension.json"))
C = json.load(open(cmpj))


def n0(x):
    if x is None:
        return "-"
    return f"{x:,.0f}" if abs(x) >= 100 else f"{x:,.1f}"


def ratio(a, b):
    return "-" if not a else f"{b / a:.2f}"


L = []
L.append("## Headline numbers, old and new (USD a week, all families, 240 hours of 20-29 Nov)\n")
L.append("| measure | old (results.md before the fix) | audit's scaled estimate | new (exact) | new / old |")
L.append("|---|---|---|---|---|")
E = C["headline"]["audit_estimate"]
for k, lab, est in (("0", "stale stock standing at 0 s", E["stale_0_5_60"][0]), ("1", "stale stock standing at 1 s", None),
                    ("5", "stale stock standing at 5 s", E["stale_0_5_60"][1]), ("60", "stale stock standing at 60 s", E["stale_0_5_60"][2])):
    a, b = So["stale_profit_per_week_all"][k], Sn["stale_profit_per_week_all"][k]
    L.append(f"| {lab} | {n0(a)} | {n0(est)} | {n0(b)} | {ratio(a, b)} |")
a, b = So["ub_per_week_all"]["50usd_5s"], Sn["ub_per_week_all"]["50usd_5s"]
L.append(f"| upper bound, 50 USD order at 5 s, 600 s reference | {n0(a)} | {n0(E['ub50_5'])} | {n0(b)} | {ratio(a, b)} |")
a, b = So["exploratory_ref60_ub50_per_week_all"]["5s"], Sn["exploratory_ref60_ub50_per_week_all"]["5s"]
L.append(f"| upper bound, 50 USD order at 5 s, 60 s reference (exploratory) | {n0(a)} | {n0(E['ref60_ub50_5'])} | {n0(b)} | {ratio(a, b)} |")
L.append(f"| change from the 600 s to the 60 s reference | {-1 + So['exploratory_ref60_ub50_per_week_all']['5s'] / So['ub_per_week_all']['50usd_5s']:+.0%} | "
         f"{-1 + E["ref60_ub50_5"] / E["ub50_5"]:+.0%} | {-1 + Sn['exploratory_ref60_ub50_per_week_all']['5s'] / Sn['ub_per_week_all']['50usd_5s']:+.0%} | |")
a, b = So["ub_per_week_all"]["20usd_5s"], Sn["ub_per_week_all"]["20usd_5s"]
L.append(f"| upper bound, 20 USD order at 5 s | {n0(a)} | - | {n0(b)} | {ratio(a, b)} |")
L.append(f"| families passing the slow screen (of 97) | {len(So['families_slow'])} | 44 (audit's own screen; 43 before) | {len(Sn['families_slow'])} | |")
L.append(f"| families passing the tradable test | {len(So['families_tradable'])} ({', '.join(So['families_tradable'])}) | unchanged (rule not affected) | "
         f"{len(Sn['families_tradable'])} ({', '.join(Sn['families_tradable']) or 'none'}) | |")
a, b = So["rt_per_week_all"]["50usd_5s"], Sn["rt_per_week_all"]["50usd_5s"]
L.append(f"| real-time rule, 50 USD at 5 s (not affected) | {n0(a)} | - | {n0(b)} | |")
L.append(f"| replay check, events checked / full match | {So['replay_checked_events']:,} / {So['replay_check_full_match_share']:.1%} | - | "
         f"{Sn['replay_checked_events']:,} / {Sn['replay_check_full_match_share']:.1%} | |")
L.append(f"| events / confirmed / triggers (not affected) | {So['events']:,} / {So['confirmed']:,} / {So['triggers']:,} | - | "
         f"{Sn['events']:,} / {Sn['confirmed']:,} / {Sn['triggers']:,} | |")
L.append("")
L.append("Extension (2-6 Nov, small categories, labelled, not pooled):\n")
L.append("| measure | old | new |")
L.append("|---|---|---|")
xs_o, xs_n = Xo["summary"], Xn["summary"]
for k in ("0", "5", "60"):
    L.append(f"| stale stock at {k} s | {n0(xs_o['stale_profit_per_week_all'][k])} | {n0(xs_n['stale_profit_per_week_all'][k])} |")
L.append(f"| upper bound 50 USD at 5 s | {n0(xs_o['ub_per_week_all']['50usd_5s'])} | {n0(xs_n['ub_per_week_all']['50usd_5s'])} |")
L.append(f"| ref60 upper bound 50 USD at 5 s | {n0(xs_o['exploratory_ref60_ub50_per_week_all']['5s'])} | {n0(xs_n['exploratory_ref60_ub50_per_week_all']['5s'])} |")
L.append(f"| real-time rule 50 USD at 5 s | {n0(xs_o['rt_per_week_all']['50usd_5s'])} | {n0(xs_n['rt_per_week_all']['50usd_5s'])} |")
xo = {r["family"]: r for r in Xo["families"]}; xn = {r["family"]: r for r in Xn["families"]}
pc0 = lambda x: "-" if x is None else f"{x:.0%}"
for f in ("elections_other", "esports_cs2", "esports_dota2"):
    if f in xn and f in xo:
        o, n = xo[f], xn[f]
        L.append(f"| {f}: stale at 5 s / UB 50 USD at 5 s / gone in 1 s | {n0(o['stale_profit_standing_per_week'].get('5'))} / "
                 f"{n0(o['ub_per_week'].get('50usd_5s'))} / {pc0(o['share_gone_1s'])} | {n0(n['stale_profit_standing_per_week'].get('5'))} / "
                 f"{n0(n['ub_per_week'].get('50usd_5s'))} / {pc0(n['share_gone_1s'])} |")
L.append("")

L.append("## Per family, old and new (USD a week; families with at least one confirmed event)\n")
L.append("| family | stale at 5 s old / new | UB 50 USD at 5 s old / new | early old / new | late old / new | ref60 UB old / new | gone 1 s old / new | slow old / new | tradable old / new |")
L.append("|---|---|---|---|---|---|---|---|---|")
rows = sorted([f for f in Fn if Fn[f].get("confirmed")], key=lambda f: -(Fn[f]["stale_profit_standing_per_week"].get("5") or 0))
pe = lambda r, p: ((r.get("parts", {}).get(p) or {}).get("ub_per_week") or {}).get("50usd_5s")
pc = lambda x: "-" if x is None else f"{x:.0%}"
yn = lambda x: "YES" if x else "no"
for f in rows:
    o, n = Fo.get(f, {}), Fn[f]
    L.append(f"| {f} | {n0(o['stale_profit_standing_per_week'].get('5'))} / {n0(n['stale_profit_standing_per_week'].get('5'))} | "
             f"{n0(o['ub_per_week'].get('50usd_5s'))} / {n0(n['ub_per_week'].get('50usd_5s'))} | {n0(pe(o, 'early'))} / {n0(pe(n, 'early'))} | "
             f"{n0(pe(o, 'late'))} / {n0(pe(n, 'late'))} | {n0(o['exploratory_ref60']['ub50_per_week'].get('5s'))} / "
             f"{n0(n['exploratory_ref60']['ub50_per_week'].get('5s'))} | {pc(o.get('share_gone_1s'))} / {pc(n.get('share_gone_1s'))} | "
             f"{yn(o.get('slow_stale_money'))} / {yn(n.get('slow_stale_money'))} | {yn(o.get('tradable'))} / {yn(n.get('tradable'))} |")
L.append("")
open(outp, "w").write("\n".join(L))
print("\n".join(L[:30]))
