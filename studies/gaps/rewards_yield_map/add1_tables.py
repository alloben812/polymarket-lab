"""Addendum 1: collects data/rewards_yield_map/add1/job_*.json into out/add1_*.csv, out/add1_accounts.json and a markdown
fragment file data/rewards_yield_map/add1/tables.md (pasted into addendum_1_results.md).  python3 -I add1_tables.py"""
import json, glob, os, math
import numpy as np, pandas as pd

LAB = "/home/user/polymarket-lab"
A = LAB + "/data/rewards_yield_map/add1/"; OUT = LAB + "/studies/gaps/rewards_yield_map/out/"
J = {}
for f in glob.glob(A + "job_*.json"):
    r = json.load(open(f)); c = r["cfg"]
    J[(c["rule"], c["budget"], c["model"], c["period"], c["fills"], c.get("stress") or "none")] = r
ver = json.load(open(OUT + "verdict.json")); ut = ver["universe_test"]


def g(rule, b, mo, per="report", fills="partial", st="none"):
    return J.get((rule, b, mo, per, fills, st))


FIELDS = ["usd_per_day", "pct_per_day", "reward_per_day", "fill_result_per_day", "capital_mean", "capital_peak", "markets", "market_days",
          "md_under_1usd_share", "fills", "fill_shares", "pairs_shares", "worst_day", "share_max", "share_median", "share_p90", "share_full_frac", "share_max_competed", "share_median_competed", "max_raw_over_rate", "m_median", "m_mean",
          "reward_removed_1usd", "scored_market_minutes", "entries"]
# --------------------------------------------------------------- accounts json + csv (all non-stress runs)
rows = []
acc = {}
for k, r in sorted(J.items(), key=lambda x: (x[0][5] != "none", x[0][3], x[0][0], x[0][1], x[0][2], x[0][4], x[0][5])):
    row = dict(rule=k[0], budget=k[1], model=k[2], period=k[3], fill_mode=k[4], stress=k[5], **{f: r[f] for f in FIELDS})
    row["top_markets"] = "; ".join(f"{a} {b} {c}" for a, b, c in r["top_markets"])
    rows.append(row)
    acc["|".join(map(str, k))] = {f: r[f] for f in FIELDS} | dict(daily=r["daily"], top_markets=r["top_markets"], fill_value_sources=r["fill_value_sources"])
pd.DataFrame(rows).to_csv(OUT + "add1_runs.csv", index=False)
json.dump(acc, open(OUT + "add1_accounts.json", "w"), indent=1, default=float)


def verdict(b, rule="add"):
    p, o = g(rule, b, "P"), g(rule, b, "O")
    cond = dict(net_P=p["usd_per_day"] > 0, net_O=o["usd_per_day"] > 0, reward_ge_1=min(p["reward_per_day"], o["reward_per_day"]) >= 1.0,
                universe=(ut["mean_net_per_md"] > 0 and ut["t_event"] > 2 and ut["market_days"] >= 100))
    if all(cond.values()):
        return "CANDIDATE", cond
    if (p["usd_per_day"] < 0 and o["usd_per_day"] < 0) or min(p["reward_per_day"], o["reward_per_day"]) < 1.0:
        return "NO EDGE", cond
    return "INCONCLUSIVE", cond


def f2(x, d=2):
    return f"{x:,.{d}f}"


SIZES = [("200 main run", "main", 200, "full"), ("200 main rule, partial", "main", 200, "partial"), ("200 addendum rule", "add", 200, "partial"),
         ("1,000", "add", 1000, "partial"), ("5,000", "add", 5000, "partial"), ("20,000", "add", 20000, "partial")]
md = []


def side_table(per):
    out = []
    for mo in ("P", "O"):
        hdr = "| " + f"model {mo}, {per} period" + " | " + " | ".join(s[0] for s in SIZES) + " |"
        out.append(hdr); out.append("|---|" + "---:|" * len(SIZES))
        spec = [("USD a day (net)", "usd_per_day", 2), ("percent a day on the account", "pct_per_day", 2), ("reward a day (after 1-USD rule)", "reward_per_day", 2),
                ("fill result a day", "fill_result_per_day", 2), ("capital in use, mean (USD)", "capital_mean", 0), ("capital in use, peak (USD)", "capital_peak", 0),
                ("markets quoted", "markets", 0), ("market-days quoted", "market_days", 0), ("share of market-days under 1 USD", "md_under_1usd_share", 3),
                ("fills (events)", "fills", 0), ("shares filled", "fill_shares", 0), ("pairs completed (shares)", "pairs_shares", 0),
                ("worst day (USD)", "worst_day", 2), ("largest share of a market's in-band score", "share_max", 3),
                ("median share (scored market-minutes)", "share_median", 3), ("90th percentile share", "share_p90", 3),
                ("share of scored minutes with the whole in-band score (empty band)", "share_full_frac", 3),
                ("largest share where competitors rest in the band", "share_max_competed", 3),
                ("median share where competitors rest in the band", "share_median_competed", 3),
                ("largest daily reward / daily pool of a market-day", "max_raw_over_rate", 3),
                ("median m (entries)", "m_median", 0), ("mean m (entries)", "m_mean", 2)]
        for lab, key, d in spec:
            vals = []
            for _, rule, b, fl in SIZES:
                r = g(rule, b, mo, per, fl)
                vals.append(f2(r[key], d) if r else "-")
            out.append(f"| {lab} | " + " | ".join(vals) + " |")
        out.append("")
    return "\n".join(out)


md.append("### Table 1. Four account sizes side by side, reporting period 28-29 November\n\n" + side_table("report"))
md.append("### Table 2. The same on the choice period 26-27 November (for reference)\n\n" + side_table("choice"))
# --------------------------------------------------------------- verdicts
vt = ["### Table 3. Verdict (wording of addendum 1)\n", "| account | net P | net O | reward a day P / O | universe test (main run) | verdict |", "|---|---:|---:|---:|---|---|"]
for b in (200, 1000, 5000, 20000):
    v, cond = verdict(b); p, o = g("add", b, "P"), g("add", b, "O")
    vt.append(f"| {b:,} USD | {f2(p['usd_per_day'])} | {f2(o['usd_per_day'])} | {f2(p['reward_per_day'])} / {f2(o['reward_per_day'])} | t {ut['t_event']:.2f}, {ut['market_days']} market-days | {v} |")
v, cond = verdict(200, "main"); p, o = g("main", 200, "P", fills="full"), g("main", 200, "O", fills="full")
vt.append(f"| 200 USD, main run (m = 1, full fills) | {f2(p['usd_per_day'])} | {f2(o['usd_per_day'])} | {f2(p['reward_per_day'])} / {f2(o['reward_per_day'])} | same | {v} (the main run's own verdict is INCONCLUSIVE: recording-gap check) |")
md.append("\n".join(vt) + "\n")
# --------------------------------------------------------------- stress
STR = [("none", "frozen addendum rule (no stress)"), ("thin", "(a) market-days with competitors' median score below 10 not eligible"),
       ("adv", "(b) pick-off: losing side of the first flat quote of each market-day filled once, judged at settlement / end mark"),
       ("thin_adv", "(c) (a) and (b)"), ("adv120", "(b') pick-off judged by the mid 120 minutes later"), ("thin_adv120", "(c') (a) and (b')"),
       ("inlist", "only markets still on the reward list of 30 November")]
sr = []
for b in (200, 1000, 5000, 20000):
    for st, lab in STR:
        row = dict(account=b, stress=st, description=lab)
        for mo in ("P", "O"):
            r = g("add", b, mo, st=st)
            for k in ("usd_per_day", "pct_per_day", "reward_per_day", "fill_result_per_day", "markets", "market_days", "fills"):
                row[f"{k}_{mo}"] = r[k] if r else None
        sr.append(row)
S = pd.DataFrame(sr); S.to_csv(OUT + "add1_stress.csv", index=False)
st_md = ["### Table 4. Stress variants defined by the audit of the main run, not part of the frozen addendum\n",
         "Reporting period 28-29 November, addendum size rule, partial fills; USD a day (percent a day on the account) as net = reward + fill result.\n",
         "| account | variant | net P | reward P | fills P | net O | reward O | fills O |", "|---|---|---:|---:|---:|---:|---:|---:|"]
for _, r in S.iterrows():
    st_md.append(f"| {r.account:,} | {r.description} | {f2(r.usd_per_day_P)} ({f2(r.pct_per_day_P, 1)}%) | {f2(r.reward_per_day_P)} | {f2(r.fill_result_per_day_P)} | "
                 f"{f2(r.usd_per_day_O)} ({f2(r.pct_per_day_O, 1)}%) | {f2(r.reward_per_day_O)} | {f2(r.fill_result_per_day_O)} |")
md.append("\n".join(st_md) + "\n")
# check of my pick-off code against the audit on the 200 main account
chk = ["### Table 5. Test of the stress code: the 200-USD main account (m = 1, full fills) against the audit's figures\n",
       "| variant | my P | audit P | my O | audit O |", "|---|---:|---:|---:|---:|"]
aud = {"thin": ("+66.2", "+54.4"), "adv": ("+15.2", "+16.1"), "thin_adv": ("-6.6", "-4.5"), "inlist": ("+115.4", "+112.9"), "none": ("+163.64", "+162.05")}
for st in ("none", "thin", "adv", "thin_adv", "inlist"):
    p, o = g("main", 200, "P", fills="full", st=st), g("main", 200, "O", fills="full", st=st)
    chk.append(f"| {st} | {f2(p['usd_per_day'])} | {aud[st][0]} | {f2(o['usd_per_day'])} | {aud[st][1]} |")
md.append("\n".join(chk) + "\n")
# --------------------------------------------------------------- size curve
grid = sorted({k[1] for k in J if k[0] == "add" and k[3] == "report" and k[5] == "none"})
curve = []
for b in grid:
    row = dict(budget=b)
    for mo in ("P", "O"):
        r = g("add", b, mo)
        row.update({f"usd_{mo}": r["usd_per_day"], f"pct_{mo}": r["pct_per_day"], f"reward_{mo}": r["reward_per_day"], f"fills_{mo}": r["fill_result_per_day"],
                    f"capmean_{mo}": r["capital_mean"], f"markets_{mo}": r["markets"], f"md_{mo}": r["market_days"]})
    curve.append(row)
C = pd.DataFrame(curve); C.to_csv(OUT + "add1_curve.csv", index=False)
cm = ["### Table 6. Size curve, reporting period (addendum rule, partial fills; sizes other than 200 / 1,000 / 5,000 / 20,000 are exploratory, not part of the frozen addendum)\n",
      "| account | net P | pct P | reward P | fill result P | markets P | net O | pct O | reward O | fill result O |", "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for _, r in C.iterrows():
    cm.append(f"| {int(r.budget):,} | {f2(r.usd_P)} | {f2(r.pct_P, 1)} | {f2(r.reward_P)} | {f2(r.fills_P)} | {int(r.markets_P)} | {f2(r.usd_O)} | {f2(r.pct_O, 1)} | {f2(r.reward_O)} | {f2(r.fills_O)} |")
md.append("\n".join(cm) + "\n")


def cross(col, level, lo_budget=200):
    """first budget >= lo where pct falls to <= level (log-linear interpolation of pct on log budget)"""
    d = C[C.budget >= lo_budget].reset_index(drop=True)
    for i in range(1, len(d)):
        if d[col][i] <= level < d[col][i - 1]:
            x0, x1 = math.log(d.budget[i - 1]), math.log(d.budget[i]); y0, y1 = d[col][i - 1], d[col][i]
            return math.exp(x0 + (y0 - level) / (y0 - y1) * (x1 - x0))
    return float("nan")


half = {}
for mo in ("P", "O"):
    p200 = C[C.budget == 200][f"pct_{mo}"].iloc[0]; p1000 = C[C.budget == 1000][f"pct_{mo}"].iloc[0]
    half[mo] = dict(pct_200=p200, halves_vs_200=cross(f"pct_{mo}", p200 / 2), pct_1000=p1000, halves_vs_1000=cross(f"pct_{mo}", p1000 / 2, 1000),
                    peak_usd=float(C[f"usd_{mo}"].max()), peak_at=int(C.budget[C[f"usd_{mo}"].idxmax()]))
json.dump(half, open(OUT + "add1_halving.json", "w"), indent=1)
md.append("### Table 7. Where the percent a day halves (log-linear interpolation on the size curve)\n\n```\n" + json.dumps(half, indent=1) + "\n```\n")
open(A + "tables.md", "w").write("\n".join(md))
print("\n".join(md))
