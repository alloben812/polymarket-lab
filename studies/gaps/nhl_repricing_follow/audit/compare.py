"""Auditor: event-by-event comparison of the auditor's recomputation with the study's event rows.
usage: python3 -I compare.py <audit_work_dir> <study_data_dir> <out_json>
Gate hours are compared with <study_data_dir>/gate_final, out-of-sample hours with <study_data_dir>/ev.
Only primary events (t0 in [40 s, 3000 s)). Values compared: D=5/B=50 shares and cost, net P&L for V_mid10, V_exit10,
V_hold; D=1 and D=30 at B=50 net V_exit10; full-fill V_exit10. Events whose valuation moment is beyond the hour
(auditor flags 'beyond') are compared on fills only."""
import sys, os, json, glob
import numpy as np, pandas as pd

W, S, outp = sys.argv[1:4]
GATE = {"2026-11-20T01", "2026-11-22T01", "2026-11-26T02", "2026-11-27T20", "2026-11-27T22"}
G = pd.read_csv(os.path.join(os.path.dirname(__file__), "..", "out", "games.csv"))
OOS_SLUGS = set(G.market_slug)
rep = {"hours": {}, "mismatch_examples": []}
allrows = []
for f in sorted(glob.glob(f"{W}/ev_*.json")):
    tag = os.path.basename(f)[3:16]
    A = json.load(open(f))
    src = f"{S}/gate_final/{tag}.parquet" if tag in GATE else f"{S}/ev/{tag}.parquet"
    B = pd.read_parquet(src) if os.path.exists(src) else pd.DataFrame()
    if len(B):
        B = B[B.kind == "primary"]
    if tag not in GATE and len(B):
        B = B[B.game_key.isin(set(G.game_key))]
    mine = [e for e in A["events"] if e["primary"] and (tag in GATE or e["slug"] in OOS_SLUGS)]
    bk = {(str(r.token)[-8:], int(r.tdet_in_hour)): r for r in B.itertuples(index=False)} if len(B) else {}
    mk = {(e["tok"], e["tdet"]): e for e in mine}
    # fuzzy re-key: an auditor event within 2 s of a study event on the same token is the same event
    # (floating-point tie at spread = 0.10 / move = 0.05 shifts the detection row by < 2 s)
    for kb in list(bk):
        if kb not in mk:
            near = [km for km in mk if km[0] == kb[0] and abs(km[1] - kb[1]) <= 2000 and km not in bk]
            if len(near) == 1:
                mk[kb] = mk.pop(near[0]); mk[kb]["fuzzy"] = near[0][1] - kb[1]
    h = {"mine": len(mine), "study": len(bk), "both": len(set(mk) & set(bk)), "only_mine": sorted(set(mk) - set(bk)),
         "only_study": sorted(set(bk) - set(mk)), "chk": A.get("chk_rate")}
    diffs = {"fill_sh": 0, "vexit": 0, "vmid": 0, "vhold": 0, "d1": 0, "d30": 0, "ff": 0, "n_vexit": 0, "n_vmid": 0}
    for key in set(mk) & set(bk):
        e, r = mk[key], bk[key]
        a5 = e.get("D5_B50");
        if not isinstance(a5, dict):
            a5 = {"sh": 0.0, "cost": 0.0, "fee": 0.0, "vmid": 0.0, "vexit": 0.0, "vhold": 0.0}
        sh_s = r.d5_b50_sh if r.ok_d5 else 0.0
        row = {"tag": tag, "tok": key[0], "tdet": key[1], "dir": e["sg"], "sh_mine": a5["sh"], "sh_study": float(sh_s),
               "cost_mine": a5["cost"], "cost_study": float(r.d5_b50_cost) if r.ok_d5 else 0.0}
        row["vhold_mine"] = a5["vhold"]; row["vhold_study"] = float(r.d5_b50_vhold - r.d5_b50_cost - r.d5_b50_fee) if r.ok_d5 else 0.0
        vx = a5["vexit"]
        row["vexit_mine"] = vx if not isinstance(vx, str) else np.nan
        row["vexit_study"] = float(r.d5_b50_vexit - r.d5_b50_cost - r.d5_b50_fee - r.d5_b50_xfee) if r.ok_d5 else 0.0
        vm = a5["vmid"]
        row["vmid_mine"] = vm if vm is not None else np.nan
        if tag in GATE:
            row["vmid_study"] = float(r.d5_b50_vmidref - r.d5_b50_cost - r.d5_b50_fee) if (r.ok_d5 and not np.isnan(r.d5_b50_vmidref)) else (0.0 if not np.isnan(r.mid10_ref) else np.nan)
        else:
            row["vmid_study"] = float(r.d5_b50_vmid - r.d5_b50_cost - r.d5_b50_fee) if r.ok_d5 else 0.0
        for D in (1, 30):
            a = e.get(f"D{D}_B50")
            v = a["vexit"] if isinstance(a, dict) else 0.0
            row[f"d{D}_mine"] = v if not isinstance(v, str) else np.nan
            ok = getattr(r, f"ok_d{D}")
            row[f"d{D}_study"] = float(getattr(r, f"d{D}_b50_vexit") - getattr(r, f"d{D}_b50_cost") - getattr(r, f"d{D}_b50_fee") - getattr(r, f"d{D}_b50_xfee")) if ok else 0.0
        ffv = a5.get("ff_vexit") if isinstance(e.get("D5_B50"), dict) else None
        row["ff_mine"] = ffv if isinstance(ffv, (int, float)) else np.nan
        row["ff_study"] = float(r.ff_b50_vexit - r.ff_b50_cost - r.ff_b50_fee - r.ff_b50_xfee)
        allrows.append(row)
        tol = lambda x, y: (np.isnan(x) or np.isnan(y)) or abs(x - y) < 0.02
        if abs(row["sh_mine"] - row["sh_study"]) > 0.01:
            diffs["fill_sh"] += 1
        for k in ("vexit", "vmid", "vhold", "d1", "d30", "ff"):
            if not tol(row[f"{k}_mine"], row[f"{k}_study"]):
                diffs[k] += 1
                if len(rep["mismatch_examples"]) < 25:
                    rep["mismatch_examples"].append({**row, "what": k})
    h["diffs"] = diffs
    rep["hours"][tag] = h
D = pd.DataFrame(allrows)
if len(D):
    for grp, sub in (("gate", D[D.tag.isin(GATE)]), ("oos", D[~D.tag.isin(GATE)])):
        s = {"events": int(len(sub)), "filled_mine": int((sub.sh_mine > 0).sum()), "filled_study": int((sub.sh_study > 0).sum())}
        for k in ("vexit", "vmid", "vhold", "d1", "d30", "ff"):
            s[k + "_mine"] = round(float(np.nansum(sub[k + "_mine"])), 2); s[k + "_study"] = round(float(np.nansum(sub[k + "_study"])), 2)
            both = sub[sub[k + "_mine"].notna() & sub[k + "_study"].notna()]
            s[k + "_both_n"] = int(len(both)); s[k + "_both_mine"] = round(float(both[k + "_mine"].sum()), 2); s[k + "_both_study"] = round(float(both[k + "_study"].sum()), 2)
        f = sub[sub.sh_mine > 0]; u = sub[sub.sh_mine == 0]
        s["ff_filled_mine"] = round(float(np.nansum(f.ff_mine)), 2); s["ff_unfilled_mine"] = round(float(np.nansum(u.ff_mine)), 2)
        s["n_f"], s["n_u"] = int(len(f)), int(len(u))
        rep[grp] = s
    D.to_csv(outp.replace(".json", "_rows.csv"), index=False)
json.dump(rep, open(outp, "w"), indent=1, default=str)
for k in ("gate", "oos"):
    print(k, rep.get(k))
for t, h in rep["hours"].items():
    print(t, h["mine"], h["study"], h["both"], len(h["only_mine"]), len(h["only_study"]), h["chk"], h["diffs"])
