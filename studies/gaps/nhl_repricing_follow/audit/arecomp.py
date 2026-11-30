"""Auditor's independent recomputation of the NHL repricing-follow rule (does not import the study's code).
usage: python3 -I arecomp.py <raw_hour_dir> <gamma_nhl.json> <out_json>
Rule from protocol.md: events on the recorded best-price rows of the market's most-recorded token (venue clock),
order at t_det + D + 1 s against the book replayed on the receive clock (ts + recv_lag_ms, applied in receive order),
limit = best price of the bought side at detection + 0.01, budget B, fee 0.05 p (1-p) per share on every taker fill.
Valuations: V_mid10 (recorded mid at t_det+600 s, two-sided, spread <= 0.10, or resolution value), V_exit10 (sell into the
book replayed at t_det+601 s with fee; leftover held to result; resolution value if resolved first), V_hold (gamma
result). Moments beyond the hour are flagged (beyond=1) instead of reading the next hour.
Extra diagnostics: replay vs recorded rows; trade prints near each fill; full-fill P&L; exit depth."""
import sys, os, glob, json, bisect
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

hd, gpath, outp = sys.argv[1:4]
tag = os.path.basename(hd.rstrip("/"))
import datetime as dt
h0 = int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
G = json.load(open(gpath))
NHL = {}
for cid, v in G.items():
    if v.get("sportsMarketType") != "moneyline":
        continue
    toks = json.loads(v["clobTokenIds"]) if isinstance(v["clobTokenIds"], str) else v["clobTokenIds"]
    px = json.loads(v["outcomePrices"]) if isinstance(v["outcomePrices"], str) else v["outcomePrices"]
    NHL[bytes.fromhex(cid[2:])] = {"slug": v["slug"], "tok": [str(t) for t in toks], "res": [float(x) for x in px],
                                   "start": v.get("gameStartTime") or v.get("eventStartTime")}
RATE, L = 0.05, 1000


def tokstr(b):
    # asset_id binary -> decimal string (archive stores 32-byte big-endian or ascii?)
    try:
        s = b.decode()
        if s.isdigit():
            return s
    except Exception:
        pass
    return str(int.from_bytes(b, "big"))


files = [f for f in sorted(glob.glob(f"{hd}/{tag}.sports*.parquet"))]
COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "bids", "asks", "price", "size",
        "side", "recv_lag_ms", "row_ordinal", "winning_asset_id"]
parts = []
for f in files:
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        mk = pf.read_row_group(g, columns=["market"])["market"]
        masks = []
        for ch in mk.chunks:
            if isinstance(ch.type, pa.DictionaryType):
                d = ch.dictionary.to_pylist()
                hit = np.array([x in NHL for x in d], bool)
                masks.append(hit[ch.indices.to_numpy(zero_copy_only=False)] if len(d) else np.zeros(len(ch), bool))
            else:
                masks.append(np.array([x in NHL for x in ch.to_pylist()], bool))
        m = np.concatenate(masks) if masks else np.zeros(0, bool)
        if not m.any():
            continue
        parts.append(pf.read_row_group(g, columns=COLS).filter(pa.array(m)))
T = pa.concat_tables([p.cast(parts[0].schema) for p in parts]) if parts else None
out = {"tag": tag, "events": [], "chk": []}
if T is None:
    json.dump(out, open(outp, "w")); sys.exit(0)
et = T["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False)
ts = T["timestamp"].cast(pa.int64()).to_numpy() - h0
lag = T["recv_lag_ms"].fill_null(0).to_numpy()
ro = T["row_ordinal"].to_numpy()
mkt = T["market"].cast(pa.binary()).to_pylist()
ast = [tokstr(x) if x is not None else None for x in T["asset_id"].cast(pa.binary()).to_pylist()]
f64 = lambda c: pc.cast(T[c], pa.float64()).to_numpy(zero_copy_only=False)
bbv, bkv, prv, szv = f64("best_bid"), f64("best_ask"), f64("price"), f64("size")
side = T["side"].to_numpy(zero_copy_only=False)
win = T["winning_asset_id"].cast(pa.binary()).to_pylist()
out["n_rows"] = int(len(T)); out["n_lag_null"] = int(T["recv_lag_ms"].null_count)
ib = np.where(et == "book")[0]
BOOKS = {i: (T["bids"][int(i)].as_py(), T["asks"][int(i)].as_py()) for i in ib}

# opening state
op = pq.read_table(glob.glob(f"{hd}/*.opening_state.parquet")[0], columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask"])
keep = np.array([x in NHL for x in op["market"].to_pylist()], bool)
op = op.filter(pa.array(keep))
OPEN = {}
for a, bl, al, b1, a1 in zip(op["asset_id"].to_pylist(), op["bids"].to_pylist(), op["asks"].to_pylist(), op["best_bid"].to_pylist(), op["best_ask"].to_pylist()):
    OPEN[tokstr(a)] = ({float(x["price"]): float(x["size"]) for x in bl or [] if float(x["size"]) > 0},
                       {float(x["price"]): float(x["size"]) for x in al or [] if float(x["size"]) > 0},
                       float(b1) if b1 is not None else 0.0, float(a1) if a1 is not None else 1.0)

# resolution rows
RESOL = {}
for i in np.where(et == "market_resolved")[0]:
    if win[i] is not None:
        RESOL[mkt[i]] = (int(ts[i]), tokstr(win[i]))

# canonical token per market = most best_bid_ask rows
ibba = np.where(et == "best_bid_ask")[0]
cnt = {}
for i in ibba:
    cnt[(mkt[i], ast[i])] = cnt.get((mkt[i], ast[i]), 0) + 1
CAN = {}
for (m, a), n in sorted(cnt.items(), key=lambda x: -x[1]):
    CAN.setdefault(m, a)


class Replay:
    def __init__(self, a):
        idx = [i for i in np.where(((et == "price_change") | (et == "book")))[0] if ast[i] == a]
        msgs = sorted(((int(ts[i] + lag[i]), int(ro[i]), i) for i in idx))
        self.rt = [x[0] for x in msgs]
        self.ix = [x[2] for x in msgs]
        self.snap = [k for k, x in enumerate(msgs) if et[x[2]] == "book"]
        self.a = a

    def at(self, q):
        n = bisect.bisect_right(self.rt, q)
        s = [k for k in self.snap if k < n]
        o = OPEN.get(self.a)
        if s:
            k0 = s[-1]; bl, al = BOOKS[self.ix[k0]]
            bids = {float(x["price"]): float(x["size"]) for x in bl or [] if float(x["size"]) > 0}
            asks = {float(x["price"]): float(x["size"]) for x in al or [] if float(x["size"]) > 0}
            start = k0 + 1
        else:
            bids, asks = (dict(o[0]), dict(o[1])) if o else ({}, {})
            start = 0
        for k in range(start, n):
            i = self.ix[k]
            p = round(float(prv[i]), 4); z = float(szv[i])
            d = bids if side[i] == "BUY" else asks
            if z > 0:
                d[p] = z
            else:
                d.pop(p, None)
        return bids, asks


def buy(bids, asks, sg, lim, budget):
    lv = sorted((p, z) for p, z in asks.items() if p <= lim + 1e-9) if sg > 0 else \
        sorted((1 - p, z) for p, z in bids.items() if p >= 1 - lim - 1e-9)
    sh = cost = fee = 0.0
    for c, z in lv:
        if budget <= 1e-9:
            break
        x = min(z, budget / c); budget -= x * c; sh += x; cost += x * c; fee += x * RATE * c * (1 - c)
    return sh, cost, fee


def sell(bids, asks, sg, sh):
    lv = sorted(((p, z) for p, z in bids.items()), reverse=True) if sg > 0 else sorted(((1 - p, z) for p, z in asks.items()), reverse=True)
    left = sh; proc = fee = 0.0
    for c, z in lv:
        if left <= 1e-9:
            break
        x = min(z, left); left -= x; proc += x * c; fee += x * RATE * c * (1 - c)
    return proc, fee, left


for m, a in CAN.items():
    info = NHL[m]
    if a not in info["tok"]:
        continue
    hold_val = info["res"][info["tok"].index(a)]
    ii = [i for i in ibba if mkt[i] == m and ast[i] == a]
    ii.sort(key=lambda i: (ts[i], ro[i]))
    t = np.array([ts[i] for i in ii], np.int64)
    bb = np.nan_to_num(np.array([bbv[i] for i in ii]), nan=0.0); bk = np.nan_to_num(np.array([bkv[i] for i in ii]), nan=1.0)
    rtv = np.array([ts[i] + lag[i] for i in ii], np.int64)
    o = OPEN.get(a)
    if o is not None:
        t = np.r_[-1, t]; bb = np.r_[o[2], bb]; bk = np.r_[o[3], bk]; rtv = np.r_[-1, rtv]
    if not len(t):
        continue
    mid = (bb + bk) / 2; spr = bk - bb; two = (bb > 0) & (bk < 1) & (bk > bb)
    st = lambda q: int(np.searchsorted(t, q, side="right")) - 1
    # receive-clock order of recorded rows for replay checks
    order_r = np.argsort(rtv, kind="stable"); rts = rtv[order_r]
    st_r = lambda q: (lambda j: int(order_r[j]) if j >= 0 else -1)(int(np.searchsorted(rts, q, side="right")) - 1)
    res = RESOL.get(m); res_t = res[0] if res else 10**13
    res_v = (1.0 if res[1] == a else 0.0) if res else None
    rp = None; last = -10**12
    trades = [(int(ts[i]), float(prv[i]), float(szv[i]), ast[i]) for i in np.where(et == "last_trade_price")[0] if mkt[i] == m]
    for i in range(len(t)):
        if t[i] < 0 or not two[i] or spr[i] > 0.10 + 1e-9:
            continue
        j = st(t[i] - 5000)
        if j < 0 or not two[j] or spr[j] > 0.05 + 1e-9 or not (0.05 - 1e-9 <= mid[j] <= 0.95 + 1e-9):
            continue
        if abs(mid[i] - mid[j]) < 0.05 - 1e-9 or t[i] - last < 60000:
            continue
        k0 = max(st(t[i] - 35000), 0)
        if mid[k0:j + 1].max() - mid[k0:j + 1].min() > 0.02 + 1e-9:
            continue
        last = t[i]
        m0 = mid[j]; sg = 1 if mid[i] > m0 else -1
        t0 = next((int(t[x]) for x in range(j + 1, i + 1) if sg * (mid[x] - m0) >= 0.01 - 1e-9), int(t[i]))
        if rp is None:
            rp = Replay(a)
        tdet = int(t[i])
        e = {"slug": info["slug"], "tok": a[-8:], "t0": t0, "tdet": tdet, "sg": sg, "m0": round(float(m0), 4),
             "bb": float(bb[i]), "bk": float(bk[i]), "primary": int(40000 <= t0 < 3000000), "det_recv": int(rtv[i])}
        lim = bk[i] + 0.01 if sg > 0 else (1 - bb[i]) + 0.01  # cost limit of the bought side
        # V_mid10
        qm = tdet + 600000
        if res and res_t <= qm:
            vm = res_v
        elif qm >= 3600000:
            vm = "beyond"
        else:
            jj = st(qm); vm = float(mid[jj]) if (jj >= 0 and two[jj] and spr[jj] <= 0.10 + 1e-9) else None
        e["vmid"] = vm; e["hold"] = hold_val
        for D in (1, 5, 30):
            q = tdet + D * 1000 + L
            if q >= res_t:
                e[f"D{D}"] = "resolved"; continue
            bids, asks = rp.at(q)
            if D == 5:
                # replay check at tdet (receive clock) and at q
                for qq in (tdet, q):
                    jr = st_r(qq)
                    if jr >= 0:
                        rb = max(bids) if (qq == q and bids) else None
                        b2, a2 = (bids, asks) if qq == q else rp.at(qq)
                        rb = max(b2) if b2 else 0.0; ra = min(a2) if a2 else 1.0
                        out["chk"].append(int(abs(rb - bb[jr]) < 1e-6 and abs(ra - bk[jr]) < 1e-6))
            for B in (20, 50):
                sh, cost, fee = buy(bids, asks, sg, lim, B)
                r = {"sh": round(sh, 4), "cost": round(cost, 4), "fee": round(fee, 4)}
                # full fill assumption at the limit
                ffs = B / lim
                for key, s_, c_, f_ in (("", sh, cost, fee), ("ff_", ffs, B, ffs * RATE * lim * (1 - lim))):
                    if s_ <= 0:
                        r[key + "vmid"] = 0.0 if key == "" else None; r[key + "vexit"] = 0.0 if key == "" else None; r[key + "vhold"] = 0.0 if key == "" else None
                        continue
                    val_tok = lambda v: v if sg > 0 else 1 - v
                    r[key + "vmid"] = None if vm in (None, "beyond") else round(s_ * val_tok(vm) - c_ - f_, 4)
                    r[key + "vhold"] = round(s_ * val_tok(hold_val) - c_ - f_, 4)
                    qx = tdet + 600000 + L
                    if res and res_t <= qx:
                        r[key + "vexit"] = round(s_ * val_tok(res_v) - c_ - f_, 4)
                    elif qx >= 3600000:
                        r[key + "vexit"] = "beyond"
                    else:
                        xb, xa = rp.at(qx)
                        proc, xfee, left = sell(xb, xa, sg, s_)
                        r[key + "vexit"] = round(proc - xfee + left * val_tok(hold_val) - c_ - f_, 4)
                        if key == "":
                            r["exit_left"] = round(left, 4); r["exit_fee"] = round(xfee, 4); r["exit_proc"] = round(proc, 4)
                if D == 5 and B == 50 and sh > 0:
                    # trade prints in canonical space within [q-10 s, q+10 s] on the bought side
                    pr = []
                    for (tt, p, z, aa) in trades:
                        if q - 10000 <= tt <= q + 10000:
                            pc_ = p if aa == a else 1 - p
                            pr.append((tt - q, round(pc_, 4), round(z, 2)))
                    r["prints"] = pr[:40]
                    r["vwap"] = round(cost / sh, 4)
                e[f"D{D}_B{B}"] = r
        out["events"].append(e)
out["chk_rate"] = [int(sum(out["chk"])), len(out["chk"])]
del out["chk"]
json.dump(out, open(outp, "w"))
print(tag, len(out["events"]), out["chk_rate"])
