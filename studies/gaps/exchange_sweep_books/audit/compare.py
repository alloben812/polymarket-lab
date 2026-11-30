"""Compare the auditor's recomputation with the author's per-hour tables (data, not code, of the author).

usage: python3 -I compare.py <audit_out_dir> <author_hours_dir> <meta_markets_parquet>
"""
import sys, json, glob, os
import numpy as np, pandas as pd

ao, hd, mp = sys.argv[1:4]
M = pd.read_parquet(mp, columns=["cid", "family", "L"]).drop_duplicates("cid").set_index("cid")
MAP = {"nhl_ml": ["sports_nhl_moneyline"], "tennis_ml": ["sports_tennis_moneyline"], "dota2": ["esports_dota2"], "weather_high": ["weather_temp_high"],
       "post_counts": ["culture_post_counts"]}
RATE = {"sports_nhl_moneyline": 0.05, "sports_tennis_moneyline": 0.05, "esports_dota2": 0.05, "weather_temp_high": 0.01, "culture_post_counts": 0.01}
rows = []
tot = {}
for f in sorted(glob.glob(f"{ao}/*.json")):
    A = json.load(open(f)); tag = A["tag"]
    evs = [pd.read_parquet(x) for x in glob.glob(f"{hd}/{tag}.*.ev.parquet")]
    rts = [pd.read_parquet(x) for x in glob.glob(f"{hd}/{tag}.*.rt.parquet")]
    ev = pd.concat(evs, ignore_index=True) if evs else pd.DataFrame(columns=["cid"])
    rt = pd.concat(rts, ignore_index=True) if rts else pd.DataFrame(columns=["cid"])
    ev["family"] = ev.cid.map(M["family"]); rt["family"] = rt.cid.map(M["family"])
    ev["L"] = ev.cid.map(M["L"]).fillna(0.0); rt["L"] = rt.cid.map(M["L"]).fillna(0.0)
    for k, fams in MAP.items():
        a = A["fam"].get(k)
        if a is None:
            continue
        e = ev[ev.family.isin(fams)].copy(); r = rt[rt.family.isin(fams)].copy()
        rate = RATE[fams[0]]
        if len(e):
            conf = e[e.conf == True]
            s5 = float((conf["pg_5"] - rate * conf["pf_5"]).sum())
            Lc = conf["L"].map(lambda x: "L1" if x == 1.0 else "L0")
            ub = 0.0
            for _, x in conf.iterrows():
                c = "L1" if x["L"] == 1.0 else "L0"
                g = x.get(f"ubg50_5_{c}"); ff = x.get(f"ubf50_5_{c}")
                if g is None or g != g:
                    g = x.get("ubg50_5_L0"); ff = x.get("ubf50_5_L0")
                ub += (g or 0) - rate * (ff or 0)
            n_ev, n_c, n_r, n_n = len(e), int((e.conf == True).sum()), int((e.conf == False).sum()), int(e.conf.isna().sum())
        else:
            s5 = ub = 0.0; n_ev = n_c = n_r = n_n = 0
        rtp = 0.0; rtn = len(r)
        if len(r):
            up = r.sgn > 0
            val = np.where(up, r["mark"], 1 - r["mark"])
            for i, (_, x) in enumerate(r.iterrows()):
                c = "L1" if x["L"] == 1.0 and "sh50_5_L1" in r else "L0"
                if x["mark"] != x["mark"] or x["mark"] is None:
                    continue
                v = val[i]
                rtp += x[f"sh50_5_{c}"] * v - x[f"cost50_5_{c}"] - rate * x[f"ff50_5_{c}"]
        # event-level match on (t0)
        mine = set(round(z[0] / 1000) for z in a["events_list"]) if a["events_list"] else set()
        theirs = set(round(z / 1000) for z in e.t0[e.conf.notna()]) if len(e) else set()
        rows.append({"tag": tag, "fam": k, "mk_mine": a["markets"], "ev_mine": a["events"], "ev_auth": n_ev,
                     "conf_mine": a["conf"], "conf_auth": n_c, "rev_mine": a["rev"], "rev_auth": n_r,
                     "noref_mine": a["noref"], "noref_auth": n_n,
                     "t0_overlap": len(mine & theirs), "t0_only_mine": len(mine - theirs), "t0_only_auth": len(theirs - mine),
                     "stale5_mine": round(a["stale"]["5"], 1), "stale5_auth": round(s5, 1),
                     "stale0_mine": round(a["stale"]["0"], 1), "stale60_mine": round(a["stale"]["60"], 1),
                     "ub50_5_mine": round(a["ub50_5"], 1), "ub50_5_auth": round(ub, 1),
                     "rt_n_mine": a["rt_n"], "rt_n_auth": rtn, "rt_pnl_mine": round(a["rt_pnl"], 1), "rt_pnl_auth": round(rtp, 1),
                     "ef_n": a["ef_n"], "ef_filled": a["ef_filled"], "ef_pnl": round(a["ef_pnl"], 1),
                     "chk": f'{a["chk_full"]}/{a["chk_n"]}', "notional": round(a["notional"]), "thin_share": round(a["notional_thin"] / a["notional"], 3) if a["notional"] else None,
                     "pc_noncanon_rows": A.get("pc_rows_noncanonical")})
df = pd.DataFrame(rows)
df = df[(df.ev_mine > 0) | (df.ev_auth > 0) | (df.rt_n_mine > 0) | (df.notional > 0)]
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 40)
print(df.to_string(index=False))
g = df.groupby("fam")[["ev_mine", "ev_auth", "conf_mine", "conf_auth", "t0_overlap", "stale5_mine", "stale5_auth", "ub50_5_mine",
                       "ub50_5_auth", "rt_n_mine", "rt_n_auth", "rt_pnl_mine", "rt_pnl_auth", "ef_n", "ef_filled", "ef_pnl", "notional"]].sum()
print(g.to_string())
df.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "compare_rows.csv"), index=False)
