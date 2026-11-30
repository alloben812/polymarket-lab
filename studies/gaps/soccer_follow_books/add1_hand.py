"""Addendum 1 hand check: three events recomputed with naive loops (no numpy search, no Book class, no cache) from the extract pickle of
the hour, printed step by step and compared with the rows of add1_compute.py.
usage: python3 -I add1_hand.py <data_dir> <tag> <market_code> [<market_code> ...]
"""
import sys, pickle, math
import pandas as pd

D, tag = sys.argv[1], sys.argv[2]
mcs = [int(x) for x in sys.argv[3:]]
wd = f"{D}/add1/extract/{tag}"
EC = pickle.load(open(f"{wd}/{tag}.cur.pkl", "rb"))
MK = pd.read_parquet(f"{D}/markets.parquet")
EV = pd.read_parquet(f"{D}/add1/events/{tag}.parquet")
ROWS = pd.read_parquet(f"{D}/add1/rows/{tag}.parquet")
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
LT = EC["ltp"]; PC = EC["pc"]; BB = EC["bba"]
res_rows = {m: (ts + lag, w) for ts, lag, m, w in EC["res"]}
print("hour", tag, "resolved rows in hour", res_rows)
for m in mcs:
    ev = EV[EV.m == m].iloc[0]
    mr = MK.iloc[m]
    print("=" * 100)
    print("market", m, mr.slug, "event row: t0", ev.t0_ms, "dir", ev["dir"], "L", ev.L, "hold0", ev.hold0, "rate", mr.fee_rate, "delay_s", mr.delay_s)
    # prints of the market on the receive clock, implied price of outcome 0
    prints = []
    for i in range(LT.shape[1]):
        a = int(LT[2][i])
        if a // 2 == m:
            rt = int(LT[0][i]) + int(LT[1][i])
            prints.append((rt, int(LT[0][i]), int(LT[6][i]), round(LT[3][i] if a % 2 == 0 else 1 - LT[3][i], 4)))
    prints.sort()
    t0 = int(ev.t0_ms)
    pre = [p for p in prints if t0 - 300000 <= p[0] < t0]
    pre_p = sorted(p[3] for p in pre)
    L = (pre_p[(len(pre_p) - 1) // 2] + pre_p[len(pre_p) // 2]) / 2
    win = [p for p in prints if t0 <= p[0] <= t0 + 5000]
    dev = [round(p[3] - L, 4) for p in win]
    k = max(range(len(dev)), key=lambda i: abs(dev[i]))
    sgm = 1 if dev[k] > 0 else -1
    print(" pre-window prints", len(pre), "range", min(pre_p), max(pre_p), "L", L, "(event row L", ev.L, ")")
    print(" decision window prints (t0..t0+5s):", [(p[0] - t0, p[3]) for p in win])
    print(" start deviation", dev[0], "max deviation", dev[k], "direction", sgm, "(event row", ev["dir"], ")")
    assert abs(L - ev.L) < 1e-9 and sgm == int(ev["dir"])
    # stored asset
    cands = {}
    for i in range(PC.shape[1]):
        a = int(PC[2][i])
        if a // 2 == m:
            cands[a] = cands.get(a, 0) + 1
    a = max([2 * m, 2 * m + 1], key=lambda x: (cands.get(x, 0), x == 2 * m))
    print(" stored asset", a, "price_change rows", cands)

    def book_at(q):
        # latest snapshot by receive time <= q (venue timestamp order), else opening state
        snaps = [b for b in EC["book"] if b[3] == a and b[0] + b[1] <= q]
        if snaps:
            s = max(snaps, key=lambda b: (b[0], b[2]))
            bids, asks, sts = dict(s[4]), dict(s[5]), s[0]
        else:
            o = EC["open"][a]; bids, asks, sts = dict(o[0]), dict(o[1]), h0
        ch = []
        for i in range(PC.shape[1]):
            if int(PC[2][i]) == a and int(PC[0][i]) >= sts and int(PC[0][i]) + int(PC[1][i]) <= q:
                ch.append((int(PC[0][i]), int(PC[6][i]), float(PC[3][i]), float(PC[4][i]), PC[5][i] > 0.5))
        ch.sort()
        for ts, ro, p, z, isbid in ch:
            d = bids if isbid else asks
            if z > 0:
                d[p] = z
            else:
                d.pop(p, None)
        if a % 2 == 1:
            bids, asks = {round(1 - p, 4): z for p, z in asks.items()}, {round(1 - p, 4): z for p, z in bids.items()}
        return bids, asks

    def recorded(q):
        best = None
        for i in range(BB.shape[1]):
            if int(BB[2][i]) == a and int(BB[0][i]) + int(BB[1][i]) <= q:
                key = (int(BB[0][i]) + int(BB[1][i]), int(BB[5][i]))
                if best is None or key >= best[0]:
                    best = (key, float(BB[3][i]), float(BB[4][i]))
        if best is None:
            o = EC["open"][a]; return o[2], o[3]
        bb, bk = best[1], best[2]
        return (bb, bk) if a % 2 == 0 else (1 - bk, 1 - bb)

    rate = float(mr.fee_rate); dly = int(round(float(mr.delay_s) * 1000))
    hold0 = float(mr.result0)
    # S1 condition
    qb, qk = recorded(t0 + 600000)
    mid = (qb + qk) / 2
    print(" recorded best bid/ask of outcome 0 at t0+600 s:", qb, qk, "mid", mid, "spread", round(qk - qb, 4), "mid600 in rows:", ROWS[ROWS.m == m].mid600.iloc[0])
    real = (mid >= L + 0.10 - 1e-9) if sgm > 0 else (mid <= L - 0.10 + 1e-9)
    print(" real move (S1 condition)", real, "rows:", ROWS[ROWS.m == m].real_move.iloc[0], " official result of outcome 0:", hold0)
    xb, xa = book_at(t0 + 600000 + dly)

    def sell_all(sg, sh):
        lv = sorted(xb.items(), reverse=True) if sg > 0 else sorted([(round(1 - p, 4), z) for p, z in xa.items()], reverse=True)
        left, pro, fee = sh, 0.0, 0.0
        for x, z in lv:
            if left <= 1e-9:
                break
            y = min(z, left); left -= y; pro += y * x; fee += y * rate * x * (1 - x)
        return pro, fee, left
    for buyer in ("B0", "S1", "S2"):
        for dsig in (5, 30, 120):
            q = t0 + dsig * 1000 + dly
            bids, asks = book_at(q)
            rb, rk = recorded(q)
            sg = sgm if buyer != "S2" else (1 if hold0 >= 0.5 else -1)
            if buyer == "S1" and not real:
                print(f" {buyer} delay {dsig}: no order (move not real)"); continue
            lv = sorted(asks.items()) if sg > 0 else sorted((round(1 - p, 4), z) for p, z in bids.items())
            ba = lv[0][0]
            print(f" {buyer} delay {dsig}: order moment t0+{q - t0} ms, replayed best bid {max(bids)} ask {min(asks)} vs recorded {rb} {rk}; side {'outcome0' if sg > 0 else 'outcome1'}; bought-side best ask {ba}")
            for B in (50, 500, 5000):
                lim = ba + 0.02 + 1e-9
                if buyer == "S2":
                    lim = min(lim, 0.97 + 1e-9)
                budget = float(B); sh = cost = fee = 0.0; fills = []
                for p, z in lv:
                    if p > lim or budget <= 1e-9:
                        break
                    x = min(z, budget / p); budget -= x * p; sh += x; cost += x * p; fee += x * rate * p * (1 - p); fills.append((p, round(x, 3)))
                hs = hold0 if sg > 0 else 1 - hold0
                pro, xf, un = sell_all(sg, sh)
                vexit = pro + un * hs - xf
                r = ROWS[(ROWS.m == m) & (ROWS.buyer == buyer) & (ROWS.delay == dsig) & (ROWS["size"] == B)].iloc[0]
                res_exit = vexit - cost - fee; res_hold = sh * hs - cost - fee
                ok = abs(r.filled - cost) < 1e-6 and abs(r.shares - sh) < 1e-6 and abs(r.res_exit - res_exit) < 1e-6 and abs(r.res_hold - res_hold) < 1e-6
                print(f"   B={B}: fills {fills} shares {sh:.3f} cost {cost:.4f} fee {fee:.4f}; exit sold {pro:.4f} fee {xf:.4f} unabsorbed {un:.2f}; value exit {vexit:.4f} hold {sh * hs:.4f}; result exit {res_exit:.4f} hold {res_hold:.4f}  | rows: filled {r.filled:.4f} shares {r.shares:.3f} exit {r.res_exit:.4f} hold {r.res_hold:.4f} -> {'SAME' if ok else 'DIFFERENT'}")
