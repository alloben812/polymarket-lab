"""Audit repro of addendum 1 orders, own code. usage: python3 -I repro.py <data_dir> <tag> <out_csv>"""
import sys, pickle, os, glob, numpy as np, pandas as pd
D, TAG, OUT = sys.argv[1:4]
X = sys.argv[4] if len(sys.argv) > 4 else f"{D}/add1/extract/{TAG}"
EXS = [pickle.load(open(p, "rb")) for p in sorted(glob.glob(f"{X}/*.cur.pkl")) + sorted(glob.glob(f"{X}/*.next.pkl"))]
MK = pd.read_parquet(f"{D}/markets.parquet")
EV = pd.read_parquet(f"{D}/ev/{TAG}.parquet"); EV = EV[EV.D == 5]
OPEN = EXS[0]["open"]
PC = np.concatenate([e["pc"] for e in EXS if e["pc"].shape[1]], axis=1)
ART = np.concatenate([e["allrt"] for e in EXS if e["allrt"].shape[1]], axis=1)
SNAP = [b for e in EXS for b in e["book"]]
RES = {}
for e in EXS:
    for ts, lag, m, w in e["res"]:
        RES[m] = (ts + lag, w)
ms = set(int(x) for x in EV.m)
def stored(m):
    a0, a1 = 2 * m, 2 * m + 1
    n0 = int((PC[2] == a0).sum()) + sum(1 for b in SNAP if b[3] == a0)
    n1 = int((PC[2] == a1).sum()) + sum(1 for b in SNAP if b[3] == a1)
    return a1 if n1 > n0 else a0
ST = {m: stored(m) for m in ms}
# per asset: one message list ordered by venue ts (then seq)
MSG = {}
for m, a in ST.items():
    sel = PC[2] == a
    c = PC[:, sel]
    msgs = [(int(c[0, i]), int(c[6, i]), int(c[0, i] + c[1, i]), "c", (float(c[3, i]), float(c[4, i]), c[5, i] > 0.5)) for i in range(c.shape[1])]
    msgs += [(int(b[0]), int(b[2]), int(b[0] + b[1]), "s", (b[4], b[5])) for b in SNAP if b[3] == a]
    msgs.sort(key=lambda t: (t[0], t[1]))
    MSG[a] = msgs
def book_at(m, q):
    """outcome-0 frame bids, asks from messages received by q, applied in venue order"""
    a = ST[m]
    o = OPEN.get(a)
    bids, asks = (dict(o[0]), dict(o[1])) if o else ({}, {})
    for ts, sq, rt, k, p in MSG[a]:
        if rt > q:
            continue
        if k == "s":
            bids, asks = dict(p[0]), dict(p[1])
        else:
            pr, z, isb = p
            d = bids if isb else asks
            if z > 0: d[pr] = z
            else: d.pop(pr, None)
    if a % 2 == 1:  # stored token is outcome 1: mirror
        bids, asks = {round(1 - p, 4): z for p, z in asks.items()}, {round(1 - p, 4): z for p, z in bids.items()}
    return bids, asks
def asks_of(bids, asks, side):
    return sorted(asks.items()) if side > 0 else sorted((round(1 - p, 4), z) for p, z in bids.items())
def bids_of(bids, asks, side):
    return sorted(bids.items(), reverse=True) if side > 0 else sorted(((round(1 - p, 4), z) for p, z in asks.items()), reverse=True)
rows = []
for _, ev in EV.iterrows():
    m = int(ev.m); t0 = int(ev.t0_ms); dr = int(ev["dir"]); L = float(ev.L)
    mk = MK.iloc[m]; rate = float(mk.fee_rate); dly = int(round(float(mk.delay_s) * 1000))
    r0 = float(mk.result0) if not pd.isna(mk.result0) else np.nan
    rt_, w = RES.get(m, (None, None))
    payer = 0 if np.isnan(r0) else (1 if r0 >= 0.5 else -1)
    # S1 condition from own book at t0+600 s
    if rt_ is not None and rt_ <= t0 + 600000:
        real = (r0 >= 0.5) if dr > 0 else (r0 < 0.5); mid = np.nan
    else:
        b, s = book_at(m, t0 + 600000)
        bb = max(b) if b else 0.0; ba = min(s) if s else 1.0
        ok = bb > 0 and ba < 1 and ba > bb and ba - bb <= 0.10 + 1e-9
        mid = (bb + ba) / 2 if ok else np.nan
        real = bool(ok and ((mid >= L + 0.1 - 1e-9) if dr > 0 else (mid <= L - 0.1 + 1e-9)))
    qx = t0 + 600000 + dly
    xres = rt_ is not None and rt_ <= qx
    xb, xa = book_at(m, qx) if not xres else ({}, {})
    seg = ART[1][ART[0] == m]
    for dl in (-10, 0, 5):
        q = (t0 + dl * 1000 + dly) if dl > 0 else (t0 + dl * 1000 - 1)
        resolved = rt_ is not None and rt_ <= q
        alive = bool(((seg >= q - 60000) & (seg <= q)).any())
        fb, fa = book_at(m, q) if (alive and not resolved) else ({}, {})
        for buyer in ("B0", "S1", "S2"):
            side = payer if buyer == "S2" else dr
            placed = alive and not resolved and not (buyer == "S1" and not real) and not (buyer == "S2" and payer == 0)
            lv = asks_of(fb, fa, side) if placed else []
            best = lv[0][0] if lv else np.nan
            for B in (50, 5000):
                sh = cost = fee = 0.0
                if lv:
                    lim = best + 0.02 + 1e-9
                    if buyer == "S2": lim = min(lim, 0.97 + 1e-9)
                    left = float(B)
                    for p, z in lv:
                        if p > lim or left <= 1e-9: break
                        x = min(z, left / p); left -= x * p; sh += x; cost += x * p; fee += x * rate * p * (1 - p)
                hs = (r0 if side > 0 else 1 - r0) if not np.isnan(r0) else np.nan
                vh = sh * hs if sh > 0 else 0.0
                pro = xf = 0.0; un = sh
                if sh > 0 and xres:
                    pro = sh * hs; un = 0.0
                elif sh > 0:
                    for p, z in bids_of(xb, xa, side):
                        if un <= 1e-9: break
                        y = min(z, un); un -= y; pro += y * p; xf += y * rate * p * (1 - p)
                rows.append(dict(tag=TAG, market=mk.slug, t0_ms=t0, buyer=buyer, delay_s=dl, size_usd=B, placed=placed, real=real, mid600=mid,
                    side=side, best_ask=best, filled=cost, shares=sh, fee=fee, exit_book_value=pro - xf, unabsorbed=un if sh > 0 else 0.0,
                    exit_value_author_conv=(pro - xf + un * hs) if sh > 0 else 0.0, hold_value=vh))
pd.DataFrame(rows).to_csv(OUT, index=False)
print(TAG, len(rows))
