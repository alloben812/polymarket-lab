"""Corrected numbers against the audit (CORRECTION.md): (1) the auditor's independent recomputation on the audited
family-hours (audit/compare_rows.csv), (2) the auditor's scaled estimate (audit/fix_estimate.json), (3) the old tables.

usage: python3 -I correction_compare.py <hours dir> <meta markets parquet> <old out dir> <new out dir> <out json>
Reads the audit folder as data; writes nothing there.
"""
import glob, json, os, sys, warnings
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd

hd, mp, oldd, newd, outp = sys.argv[1:6]
HERE = os.path.dirname(os.path.abspath(__file__))
M = pd.read_parquet(mp, columns=["cid", "family", "L"]).drop_duplicates("cid").set_index("cid")
MAP = {"nhl_ml": "sports_nhl_moneyline", "tennis_ml": "sports_tennis_moneyline", "dota2": "esports_dota2",
       "weather_high": "weather_temp_high", "post_counts": "culture_post_counts"}
RATE = {"sports_nhl_moneyline": 0.05, "sports_tennis_moneyline": 0.05, "esports_dota2": 0.05, "weather_temp_high": 0.01,
        "culture_post_counts": 0.01}
A = pd.read_csv(f"{HERE}/audit/compare_rows.csv")
A = A[A.ev_mine > 0]   # family-hours the auditor recomputed (30)
rows = []
for tag in sorted(A.tag.unique()):
    ev = pd.concat([pd.read_parquet(x) for x in glob.glob(f"{hd}/{tag}.*.ev.parquet")], ignore_index=True)
    ev["family"] = ev.cid.map(M["family"]); ev["L"] = ev.cid.map(M["L"]).fillna(0.0)
    for _, a in A[A.tag == tag].iterrows():
        fam = MAP[a.fam]; rate = RATE[fam]
        c = ev[(ev.family == fam) & (ev.conf == True)]
        s5 = float((c["pg_5"] - rate * c["pf_5"]).sum()) if len(c) else 0.0
        ub = 0.0
        for _, x in c.iterrows():
            k = "L1" if x["L"] == 1.0 else "L0"
            g, f = x.get(f"ubg50_5_{k}"), x.get(f"ubf50_5_{k}")
            if g is None or g != g:
                g, f = x.get("ubg50_5_L0"), x.get("ubf50_5_L0")
            ub += (g or 0) - rate * (f or 0)
        rows.append({"tag": tag, "fam": a.fam, "conf_new": int(len(c)), "conf_audit": int(a.conf_mine),
                     "stale5_new": round(s5, 1), "stale5_audit": float(a.stale5_mine), "stale5_old": float(a.stale5_auth),
                     "ub50_5_new": round(ub, 1), "ub50_5_audit": float(a.ub50_5_mine), "ub50_5_old": float(a.ub50_5_auth)})
R = pd.DataFrame(rows)
R["was_missing"] = (R.stale5_old == 0) & (R.stale5_audit != 0)
tot = {}
for name, sub in (("all", R), ("previously_missing", R[R.was_missing]), ("previously_kept", R[~R.was_missing])):
    tot[name] = {"family_hours": int(len(sub)), "conf_new": int(sub.conf_new.sum()), "conf_audit": int(sub.conf_audit.sum()),
                 "stale5_new": round(float(sub.stale5_new.sum()), 1), "stale5_audit": round(float(sub.stale5_audit.sum()), 1),
                 "stale5_old": round(float(sub.stale5_old.sum()), 1), "ub50_5_new": round(float(sub.ub50_5_new.sum()), 1),
                 "ub50_5_audit": round(float(sub.ub50_5_audit.sum()), 1), "ub50_5_old": round(float(sub.ub50_5_old.sum()), 1)}
for k in ("stale5", "ub50_5"):
    d = (R[f"{k}_new"] - R[f"{k}_audit"]).abs() / R[f"{k}_audit"].abs().clip(lower=1)
    tot[f"{k}_family_hours_within_1pct"] = int((d <= 0.01).sum()); tot[f"{k}_family_hours_within_5pct"] = int((d <= 0.05).sum())
    tot[f"{k}_max_rel_diff"] = round(float(d.max()), 4)

# (2) auditor's scaled estimate and (3) old tables
E = json.load(open(f"{HERE}/audit/fix_estimate.json"))
Fn = {r["family"]: r for r in json.load(open(f"{newd}/families.json"))}
Fo = {r["family"]: r for r in json.load(open(f"{oldd}/families.json"))}
Sn, So = json.load(open(f"{newd}/summary.json")), json.load(open(f"{oldd}/summary.json"))
fam_cmp = []
for e in E["families"]:
    f = e["family"]; n = Fn.get(f, {}); o = Fo.get(f, {})
    pe = lambda r, p: ((r.get("parts", {}).get(p) or {}).get("ub_per_week") or {}).get("50usd_5s")
    px = lambda r, p: ((r.get("exploratory_ref60") or {}).get("parts", {}).get(p) or {}).get("ub50_5s_per_week") if r else None
    fam_cmp.append({"family": f, "ub50_5_early_old": pe(o, "early"), "ub50_5_early_est": e["ub50_5_est_early"], "ub50_5_early_new": pe(n, "early"),
                    "ub50_5_late_old": pe(o, "late"), "ub50_5_late_est": e["ub50_5_est_late"], "ub50_5_late_new": pe(n, "late"),
                    "slow_old": o.get("slow_stale_money"), "slow_est": e["slow_est"], "slow_new": n.get("slow_stale_money"),
                    "tradable_old": o.get("tradable"), "tradable_new": n.get("tradable")})
out = {"audited_family_hours": tot, "audited_rows": rows,
       "headline": {"old": {"stale_0_1_5_60": [So["stale_profit_per_week_all"][k] for k in ("0", "1", "5", "60")],
                            "ub50_5": So["ub_per_week_all"]["50usd_5s"], "ref60_ub50_5": So["exploratory_ref60_ub50_per_week_all"]["5s"],
                            "slow": len(So["families_slow"]), "tradable": So["families_tradable"]},
                    "audit_estimate": {"stale_0_5_60": [E["totals"]["stale0_est"], E["totals"]["stale5_est"], E["totals"]["stale60_est"]],
                                       "ub50_5": E["totals"]["ub50_5_est_per_week"], "ref60_ub50_5": E["totals"]["ref60_est"],
                                       "newly_slow": E["totals"]["newly_slow"]},
                    "new": {"stale_0_1_5_60": [Sn["stale_profit_per_week_all"][k] for k in ("0", "1", "5", "60")],
                            "ub50_5": Sn["ub_per_week_all"]["50usd_5s"], "ref60_ub50_5": Sn["exploratory_ref60_ub50_per_week_all"]["5s"],
                            "slow": len(Sn["families_slow"]), "tradable": Sn["families_tradable"]}},
       "flags_changed": {"slow_added": sorted(set(Sn["families_slow"]) - set(So["families_slow"])),
                         "slow_removed": sorted(set(So["families_slow"]) - set(Sn["families_slow"])),
                         "tradable_added": sorted(set(Sn["families_tradable"]) - set(So["families_tradable"])),
                         "tradable_removed": sorted(set(So["families_tradable"]) - set(Sn["families_tradable"]))},
       "families_vs_estimate": fam_cmp}
json.dump(out, open(outp, "w"), indent=1)
print(json.dumps({k: v for k, v in out.items() if k not in ("audited_rows", "families_vs_estimate")}, indent=1))
