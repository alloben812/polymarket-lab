import glob, json, datetime as dt, numpy as np, pandas as pd, pyarrow.parquet as pq
import os as _os
LAB = _os.path.normpath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../..")); R0 = LAB + "/data/rewards_yield_map"; BLD = R0 + "/build"; OUT = LAB + "/data/round4_r01_new_market_hours"; RES = LAB + "/studies/gaps/round4/r01_new_market_hours/out"
M0 = int(dt.datetime(2026, 11, 26, tzinfo=dt.timezone.utc).timestamp()) // 60
young = set(json.load(open(OUT + "/young_ci.json")))
op = pq.read_table(R0 + "/ext/opening.parquet", columns=["ci"]).to_pandas(); opset = set(op.ci.unique().tolist())
rep = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(OUT + "/replay/*.parquet"))]).drop_duplicates(["ci", "minute_idx"])
parts = [pq.read_table(f"{BLD}/min_2026-11-26.s{j}.parquet", columns=["ci", "minute", "valid_q"]).to_pandas() for j in range(3)]
T = pd.concat(parts); T["minute_idx"] = (T.minute - M0).astype(np.int32)
m = T.merge(rep, on=["ci", "minute_idx"], suffixes=("_t", "_r"))
m["inop"] = m.ci.isin(opset); m["young"] = m.ci.isin(young)
res = {}
res["day26_rows_compared"] = int(len(m)); res["day26_valid_agree_inop"] = float((m[m.inop].valid_q == m[m.inop].valid).mean()); res["day26_valid_agree_not_inop"] = float((m[~m.inop].valid_q == m[~m.inop].valid).mean())
res["young_markets_in_opening_file"] = int(len(young & opset)); res["young_valid_agree_all_days_day26_rows"] = float((m[m.young].valid_q == m[m.young].valid).mean()) if m.young.any() else None
res["opening_markets_in_worklist_day26"] = int(m[m.inop].ci.nunique())
F = pd.read_csv(OUT + "/fills_marked_P.csv", usecols=["ci", "minute_idx", "pnl_c", "bucket", "young"])
aff = F[(F.minute_idx + 121 < 1440) & F.ci.isin(opset)]
res["fills_P_c_mark_on_day26_in_opening_markets"] = int(len(aff)); res["fills_P_total"] = int(len(F)); res["pnl_c_of_those"] = float(aff.pnl_c.sum()); res["pnl_c_all"] = float(F.pnl_c.sum())
res["of_which_young"] = int(aff.young.sum())
json.dump(res, open(RES + "/opening_diag.json", "w"), indent=1); print(json.dumps(res, indent=1))
