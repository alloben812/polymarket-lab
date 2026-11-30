"""Diagnostic (not a deciding number): state at the start of the coverage of the markets that were already settled (best bid >= 0.97) at g0 and were therefore
left out as 'censored_left_already_settled'. usage: python3 -I diag_left.py <data_dir> <out_csv>"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, extio
D, OUTC = sys.argv[1:3]
st = pd.read_parquet(f"{D}/events_work/markets_status.parquet")
st = st[st.status == "censored_left_already_settled"]
rows = []
for g, x in st.groupby("group"):
    e = extio.load(f"{D}/ext/{g}.npz"); op = e["open"]
    for m in x.m:
        o = op.get(2 * int(m))
        if o is None: continue
        bids, asks = o[0], o[1]
        bb = max(bids) if bids else 0.0; ba = min(asks) if asks else np.nan
        dep = sum(p * z for p, z in asks.items() if p <= 0.99 + 1e-9)
        rows.append({"m": int(m), "group": g, "bid": bb, "ask": ba, "depth99": dep})
d = pd.DataFrame(rows)
d.to_csv(OUTC, index=False)
print("markets", len(d), "with any ask", int(d.ask.notna().sum()), "with ask <= 0.99", int((d.depth99 > 0).sum()), "median best ask", d.ask.median(), "median depth99", d.depth99.median(),
      "share depth99 >= 20", float((d.depth99 >= 20).mean()))
