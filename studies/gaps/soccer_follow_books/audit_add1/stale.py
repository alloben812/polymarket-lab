"""exit-book staleness and competing prints around the order moment, audit hours. usage: python3 -I stale.py <data_dir> <tag> <extract_dir>"""
import sys, glob, pickle, json, numpy as np, pandas as pd
D, TAG, X = sys.argv[1:4]
EXS = [pickle.load(open(p, "rb")) for p in sorted(glob.glob(f"{X}/*.cur.pkl")) + sorted(glob.glob(f"{X}/*.next.pkl"))]
ART = np.concatenate([e["allrt"] for e in EXS], axis=1); LT = np.concatenate([e["ltp"] for e in EXS if e["ltp"].shape[1]], axis=1)
MK = pd.read_parquet(f"{D}/markets.parquet"); EV = pd.read_parquet(f"{D}/ev/{TAG}.parquet"); EV = EV[EV.D == 5]
R = pd.read_csv(f"{D}/audit_add1/repro_{TAG}.csv")
out = []
for _, ev in EV.iterrows():
    m = int(ev.m); t0 = int(ev.t0_ms); dly = int(round(float(MK.iloc[m].delay_s) * 1000)); qx = t0 + 600000 + dly
    seg = np.sort(ART[1][ART[0] == m]); before = seg[seg <= qx]
    lm = (LT[2] // 2 == m); lrt = LT[0][lm] + LT[1][lm]; usd = (LT[3][lm] * LT[4][lm])
    for d in (5, 120):
        q = t0 + d * 1000 + dly
        comp = float(usd[(lrt > q) & (lrt <= q + 2000)].sum())
        f = R[(R.t0_ms == t0) & (R.delay_s == d) & (R.size_usd == 5000) & (R.buyer == "B0")]
        out.append(dict(tag=TAG, m=m, t0=t0, d=d, exit_last_msg_age_s=(qx - before[-1]) / 1000 if len(before) else None,
                        msgs_60s_before_exit=int(((before >= qx - 60000)).sum()), prints_usd_next_2s=comp,
                        b0_5000_filled=float(f.filled.iloc[0]) if len(f) else None))
print(json.dumps(out))
