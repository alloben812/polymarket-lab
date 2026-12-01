"""R3-01 audit of single filled orders: own minimal replay (pandas, no Book class) of queue Q at T and the cumulative tape volume
at/through our price after T. usage: python3 -I audit_fills.py <ext_pkl> <mk_json> <slug> <Up|Down> <price> <T_offset_s>"""
import sys, json, pickle
import numpy as np, pandas as pd
ext, mkp, slug, side, price, off = sys.argv[1:7]
price = float(price); off = float(off)
E = pickle.load(open(ext, "rb")); tag = E["tag"]
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").timestamp())
mk = [m for m in json.load(open(mkp)) if m["slug_asked"] == slug][0]
mb = bytes.fromhex(mk["cid"][2:]); t1 = mk["t0"] + 300
T = int(round((t1 + off - h0) * 1000))
pc = E["pc"]; pc = pc[pc.m == mb]
a = pc.a.value_counts().index[0]
up_tok = int(mk["tokens"][mk["outcomes"].index("Up")])
print("stored token is Up:", int.from_bytes(a, "big") == up_tok)
pc = pc[pc.a == a].copy(); pc["rt"] = pc.ts + pc.lag
bk = E["book"]; bk = bk[(bk.m == mb) & (bk.a == a)].copy(); bk["rt"] = bk.ts + bk.lag
snap = bk[bk.rt <= T].sort_values(["ts", "ro"]).tail(1)
if len(snap):
    bids = dict(snap.bids.iloc[0]); asks = dict(snap.asks.iloc[0]); sts = int(snap.ts.iloc[0])
else:
    o = E["open"][a]; bids = dict(o[0]); asks = dict(o[1]); sts = -(1 << 60)
ch = pc[(pc.rt <= T) & (pc.ts >= sts)].sort_values(["ts", "ro"])
for p, z, sd in zip(ch.p.round(4), ch.z, ch.side):
    d = bids if sd == "BUY" else asks
    if z > 0: d[p] = z
    else: d.pop(p, None)
lvl = price if side == "Up" else round(1 - price, 4)
Q = (bids if side == "Up" else asks).get(lvl, 0.0)
print("T ms", T, "best bid", max(bids) if bids else None, "best ask", min(asks) if asks else None, "level", lvl, "Q", Q)
tc = E["tc"]; tc = tc[(tc.m == mb) & (tc.a == a)].copy(); tc["rt"] = tc.ts + tc.lag
tc = tc.sort_values(["rt", "ts", "ro"])
want = "SELL" if side == "Up" else "BUY"
end = (t1 + 120 - h0) * 1000
res = [r for r in E["res"].itertuples() if r.m == mb]
rq = min([r.ts + r.lag for r in res], default=None)
if rq is not None: end = min(end, rq)
print("resolved row at ms", rq, "= t1 +", None if rq is None else (rq / 1000 + h0 - t1), "s")
x = tc[(tc.rt > T) & (tc.rt < end) & (tc.side == want)]
x = x[(np.abs(x.p - lvl) < 1e-6) | ((x.p < lvl - 1e-6) if side == "Up" else (x.p > lvl + 1e-6))]
cum = 0.0; qa = Q; got = 0.0
for r in x.itertuples():
    thr = (r.p < lvl - 1e-6) if side == "Up" else (r.p > lvl + 1e-6)
    if thr: qa = 0.0; f = r.z
    else:
        take = min(r.z, qa); qa -= take; f = r.z - take
    got += f
    if "-v" in sys.argv: print(f"  t+{(r.rt - T) / 1000:.3f}s p={r.p} size={r.z:.2f} fill={f:.2f} cum_fill={got:.2f} queue_left={qa:.2f}")
print("total filled by independent calc (all trades counted as the main rule):", round(got, 2))
# info only: fills if prints strictly through our level are NOT counted (only trades at our price)
qa = Q; got2 = 0.0; thr_vol = 0.0
for r in x.itertuples():
    thr = (r.p < lvl - 1e-6) if side == "Up" else (r.p > lvl + 1e-6)
    if thr: thr_vol += r.z; continue
    take = min(r.z, qa); qa -= take; got2 += r.z - take
print("info: volume of prints through our level", round(thr_vol, 2), "; fills counting only trades at our price", round(got2, 2))
