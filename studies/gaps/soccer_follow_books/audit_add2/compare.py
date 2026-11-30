"""Compare audit repro rows with the author's per-hour parquet rows. usage: python3 -I compare.py"""
import glob, json, numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/soccer_follow_books"
A = f"{D}/audit_add2"
res = {}
allo = []; alle = []
for f in sorted(glob.glob(f"{A}/r_*.orders.csv")):
    mine = pd.read_csv(f); tag = mine.tag.iloc[0]
    me0 = pd.read_csv(f.replace(".orders.", ".events."))
    mine["t0_ms"] = np.repeat(me0.t0_ms.values, 36)
    au = pd.concat([pd.read_parquet(p) for p in glob.glob(f"{D}/add2/rows/{tag}.*.orders.parquet")])
    au = au[au.lead_ms.isin([30000, 3000, 1]) & au["size"].isin([50, 5000])]
    k = ["m", "t0_ms", "buyer", "lead_ms", "size", "cap"]
    j = mine.merge(au[k + ["placed", "filled", "shares", "res_exit", "res_hold", "best_ask"]], on=k, how="outer", suffixes=("", "_a"), indicator=True)
    j["d_fill"] = (j.filled - j.filled_a).abs(); j["d_sh"] = (j.shares - j.shares_a).abs()
    j["d_rx"] = (j.res_exit - j.res_exit_a).abs(); j["d_rh"] = (j.res_hold - j.res_hold_a).abs()
    j["same"] = (j._merge == "both") & (j.placed == j.placed_a) & (j.d_fill < 1e-6) & (j.d_sh < 1e-6) & (j.d_rx < 1e-6) & (j.d_rh < 1e-6)
    allo.append(j)
    me = pd.read_csv(f.replace(".orders.", ".events."))
    ae = pd.concat([pd.read_parquet(p) for p in glob.glob(f"{D}/add2/rows/{tag}.*.events.parquet")])
    je = me.merge(ae[["m", "t0_ms", "tq_ms", "real_move"]], on=["m", "t0_ms"], how="outer", indicator=True)
    alle.append(je)
O = pd.concat(allo); E = pd.concat(alle)
print("order lines", len(O), "matched both", int((O._merge == "both").sum()), "SAME", int(O.same.sum()), "DIFFERENT", int((~O.same).sum()))
print("max abs diff filled %.3g shares %.3g res_exit %.3g res_hold %.3g" % (O.d_fill.max(), O.d_sh.max(), O.d_rx.max(), O.d_rh.max()))
bad = O[~O.same]
if len(bad):
    print(bad[["tag", "m", "buyer", "lead_ms", "size", "cap", "placed", "placed_a", "filled", "filled_a", "res_exit", "res_exit_a", "best_ask", "best_ask_a"]].head(30).to_string())
print("events", len(E), "both", int((E._merge == "both").sum()))
E["tq_same"] = E.tq_ms_x == E.tq_ms_y
E["real_same"] = E.real == E.real_move
print("tq same", int(E.tq_same.sum()), "of", len(E), "; real flag same", int(E.real_same.sum()), "; strict-reading tq differs in", int((E.tq_strict_ms != E.tq_ms_x).sum()))
print(E[~E.tq_same][["tag", "m", "t0_ms", "tq_ms_x", "tq_ms_y", "tq_strict_ms"]].to_string())
print("market age at order (ms since last row) 30s/3s/1ms: max", E.age30.max(), E.age3.max(), E.age0.max(), "; >10 s:", int((E.age30 > 10000).sum()), int((E.age3 > 10000).sum()), int((E.age0 > 10000).sum()))
print(E[["tag", "m", "t0_ms", "tq_ms_x", "age30", "age3", "age0", "real"]].to_string())
json.dump({"lines": int(len(O)), "same": int(O.same.sum()), "events": int(len(E)), "tq_same": int(E.tq_same.sum()), "real_same": int(E.real_same.sum())}, open(
    "/home/user/polymarket-lab/studies/gaps/soccer_follow_books/audit_add2/compare_out.json", "w"))
