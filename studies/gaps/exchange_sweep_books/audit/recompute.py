"""Independent recomputation (auditor's own code; does not import the author's modules).

usage: python3 -I recompute.py <raw_hour_dir> <meta_markets_parquet> <out_json>
For each category file in <raw_hour_dir> (sports, esports, weather, pop-culture) and for four target families
(tennis match winner, Dota 2, weather highest temperature, tweet counts), recomputes from the raw archive:
repricing events (protocol section 3), stale profit standing at 0/1/2/5/30/60 s (section 4), upper bound of a 50 USD
order at 5 s + taker delay (section 5), the real-time two-print follower (section 6, 50 USD, 5 s), plus two auditor
diagnostics: (a) an event-follower with no future information (buy at detection + 5 s + L at most 0.01 through the
best price at detection, mark 10 min later) and (b) share of trade notional printed while the canonical book is
"thin" (spread > 0.05 or mid outside [0.05, 0.95]) -- trades that the protocol's event definition can never see.
Book replay is done on the receive clock in row_ordinal order (author: venue clock + snapshot receive time).
"""
import sys, os, re, json, glob
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import pandas as pd

hour_dir, meta_path, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
tag = os.path.basename(hour_dir.rstrip("/"))
h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)

M = pd.read_parquet(meta_path, columns=["cid", "slug", "smt"]).drop_duplicates("cid")


def fam_of(slug, smt):
    s = slug if isinstance(slug, str) else ""
    smt = smt if isinstance(smt, str) else None
    if re.match(r"(atp|wta|itf|tennis)-", s):
        if smt in ("moneyline", "tennis_first_set_winner", "tennis_set_winner", "tennis_completed_match"):
            return "tennis_ml"
        if (smt is None or smt != smt) and not re.search(r"spread|handicap|total|o-u|over|under|games", s):
            return "tennis_ml"
        return None
    if s.startswith("dota2-"):
        return "dota2"
    if s.startswith("nhl-"):
        if smt == "moneyline" or ((smt is None) and not re.search(r"spread|total|handicap|o-u|pt5", s)):
            return "nhl_ml"
        return None
    if "highest-temperature" in s:
        return "weather_high"
    if re.search(r"(^|-)(tweets|posts)(-|$)", s):
        return "post_counts"
    return None


FAM = {}
for c, s, t in zip(M.cid, M.slug, M.smt):
    f = fam_of(s, t)
    if f:
        FAM[bytes.fromhex(c[2:])] = f
RATE = {"nhl_ml": 0.05, "tennis_ml": 0.05, "dota2": 0.05, "weather_high": 0.01, "post_counts": 0.01}
LAT = {"nhl_ml": 1.0, "tennis_ml": 1.0, "dota2": 1.0, "weather_high": 0.0, "post_counts": 0.0}

# opening state
op = pq.read_table(glob.glob(f"{hour_dir}/*.opening_state.parquet")[0],
                   columns=["market", "asset_id", "bids", "asks", "best_bid", "best_ask"])
op_m = op["market"].to_pylist()
keep = np.array([m in FAM for m in op_m])
op = op.filter(pa.array(keep))
OPEN = {}
for a, bl, al, bb, bk in zip(op["asset_id"].to_pylist(), op["bids"].to_pylist(), op["asks"].to_pylist(),
                             op["best_bid"].to_pylist(), op["best_ask"].to_pylist()):
    OPEN[a] = ({float(x["price"]): float(x["size"]) for x in (bl or []) if float(x["size"]) > 0},
               {float(x["price"]): float(x["size"]) for x in (al or []) if float(x["size"]) > 0},
               float(bb) if bb is not None else 0.0, float(bk) if bk is not None else 1.0)
del op

out = {"tag": tag, "fam": {}}
COLS = ["event_type", "timestamp", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side",
        "recv_lag_ms", "row_ordinal", "winning_asset_id"]

files = sorted(glob.glob(f"{hour_dir}/{tag}.*.parquet"))
files = [f for f in files if "opening_state" not in f and "provenance" not in f]
recs = {"bba": [], "pc": [], "tr": [], "res": [], "book": []}
for f in files:
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        t = pf.read_row_group(g, columns=COLS)
        mk = t["market"].cast(pa.binary()).to_pylist() if not isinstance(t["market"].type, pa.DictionaryType) else None
        col = t["market"]
        masks = []
        for ch in col.chunks:
            d = ch.dictionary.to_pylist()
            hit = np.array([x in FAM for x in d], dtype=bool)
            masks.append(hit[ch.indices.to_numpy(zero_copy_only=False)] if len(d) else np.zeros(len(ch), bool))
        m = np.concatenate(masks)
        if not m.any():
            continue
        t = t.filter(pa.array(m))
        et = t["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False)
        df = pd.DataFrame({"et": et, "ts": t["timestamp"].cast(pa.int64()).to_numpy() - h0,
                           "m": t["market"].cast(pa.binary()).to_pylist(), "a": t["asset_id"].cast(pa.binary()).to_pylist(),
                           "bb": pc.cast(t["best_bid"], pa.float64()).to_numpy(zero_copy_only=False),
                           "bk": pc.cast(t["best_ask"], pa.float64()).to_numpy(zero_copy_only=False),
                           "p": pc.cast(t["price"], pa.float64()).to_numpy(zero_copy_only=False),
                           "z": pc.cast(t["size"], pa.float64()).to_numpy(zero_copy_only=False),
                           "side": t["side"].to_numpy(zero_copy_only=False),
                           "lag": t["recv_lag_ms"].to_numpy(), "ro": t["row_ordinal"].to_numpy(),
                           "win": t["winning_asset_id"].to_pylist()})
        recs["bba"].append(df[df.et == "best_bid_ask"][["ts", "m", "a", "bb", "bk", "ro"]])
        recs["pc"].append(df[df.et == "price_change"][["ts", "lag", "a", "p", "z", "side", "ro"]])
        recs["tr"].append(df[df.et == "last_trade_price"][["ts", "m", "a", "p", "z", "side"]])
        recs["res"].append(df[df.et == "market_resolved"][["ts", "m", "win"]])
        if (et == "book").any():
            bt = t.filter(pa.array(et == "book"))
            bt2 = pq.ParquetFile(f).read_row_group(g, columns=["event_type", "market", "bids", "asks"])
            # read the book levels of the same filtered rows
            bt2 = bt2.filter(pa.array(m)).filter(pa.array(et == "book"))
            recs["book"].append(pd.DataFrame({"ts": bt["timestamp"].cast(pa.int64()).to_numpy() - h0,
                                              "lag": bt["recv_lag_ms"].to_numpy(), "ro": bt["row_ordinal"].to_numpy(),
                                              "a": bt["asset_id"].cast(pa.binary()).to_pylist(),
                                              "bids": bt2["bids"].to_pylist(), "asks": bt2["asks"].to_pylist()}))
R = {k: (pd.concat(v, ignore_index=True) if v else pd.DataFrame()) for k, v in recs.items()}
bba, PC, TR, RES, BK = R["bba"], R["pc"], R["tr"], R["res"], R["book"]
out["rows"] = {k: int(len(v)) for k, v in R.items()}
if not len(bba):
    json.dump(out, open(out_path, "w")); sys.exit(0)

# canonical asset per market: most best_bid_ask rows
cnt = bba.groupby(["m", "a"]).size().reset_index(name="n").sort_values("n", ascending=False).drop_duplicates("m")
CAN = dict(zip(cnt.m, cnt.a))
# diagnostic: do price_change rows exist for the non-canonical token of a market?
a2m = dict(zip(bba.a, bba.m))
pc_assets = set(PC.a.unique()) if len(PC) else set()
out["pc_noncanonical_assets"] = int(sum(1 for a in pc_assets if a in a2m and CAN.get(a2m[a]) != a))
out["pc_rows_noncanonical"] = int(PC.a.map(lambda a: a in a2m and CAN.get(a2m[a]) != a).sum()) if len(PC) else 0
resol = {}
for ts, m, w in zip(RES.ts, RES.m, RES.win):
    if m in CAN and w is not None:
        resol[CAN[m]] = (int(ts), 1.0 if w == CAN[m] else 0.0)


class Book:
    """replay on the receive clock: messages ordered by row_ordinal, applied when ts + lag <= query"""
    def __init__(self, a):
        o = OPEN.get(a)
        self.init = (dict(o[0]), dict(o[1])) if o else ({}, {})
        msgs = []
        if len(BK):
            for ts, lag, ro, bl, al in BK[BK.a == a][["ts", "lag", "ro", "bids", "asks"]].itertuples(index=False):
                msgs.append((ro, ts + lag, "S", ({float(x["price"]): float(x["size"]) for x in (bl or []) if float(x["size"]) > 0},
                                               {float(x["price"]): float(x["size"]) for x in (al or []) if float(x["size"]) > 0})))
        sub = PCg.get(a)
        if sub is not None:
            for ts, lag, p, z, sd, ro in sub:
                msgs.append((ro, ts + lag, "C", (round(p, 4), z, sd == "BUY")))
        msgs.sort(key=lambda x: x[0])
        self.msgs = msgs
        self.rt = np.array([x[1] for x in msgs]) if msgs else np.zeros(0)

    def at(self, q):
        bids, asks = dict(self.init[0]), dict(self.init[1])
        for ro, rt, k, v in self.msgs:
            if rt > q:
                continue  # not yet received (receive order ~ row order; skip late ones)
            if k == "S":
                bids, asks = dict(v[0]), dict(v[1])
            else:
                p, z, isb = v
                d = bids if isb else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
        return bids, asks


PCg = {}
if len(PC):
    for a, g in PC.groupby("a"):
        PCg[a] = list(g[["ts", "lag", "p", "z", "side", "ro"]].itertuples(index=False, name=None))

# trades in canonical space
TRc = {}
notional_thin = {}
for ts, m, a, p, z, sd in TR[["ts", "m", "a", "p", "z", "side"]].itertuples(index=False):
    c = CAN.get(m)
    if c is None:
        continue
    if a != c:
        p = 1 - p; sd = "SELL" if sd == "BUY" else "BUY"
    TRc.setdefault(c, []).append((int(ts), p, z, 1 if sd == "BUY" else -1))
for c in TRc:
    TRc[c].sort()

res_fam = {}
for fam in RATE:
    res_fam[fam] = {"markets": 0, "events": 0, "conf": 0, "rev": 0, "noref": 0, "stale": {d: 0.0 for d in (0, 1, 2, 5, 30, 60)},
                    "ub50_5": 0.0, "ub50_5_list": [], "chk_full": 0, "chk_n": 0, "rt_n": 0, "rt_filled": 0, "rt_pnl": 0.0,
                    "ef_n": 0, "ef_filled": 0, "ef_pnl": 0.0, "ef_pnl_list": [], "notional": 0.0, "notional_thin": 0.0,
                    "slow_ev": 0, "slow_ub50_5": 0.0, "events_list": []}

for m, a in CAN.items():
    fam = FAM[m]; F = res_fam[fam]; rate = RATE[fam]; L = LAT[fam]
    F["markets"] += 1
    s = bba[bba.a == a].sort_values(["ts", "ro"])
    t = s.ts.to_numpy().astype(np.int64); bb = np.nan_to_num(s.bb.to_numpy(), nan=0.0); bk = np.nan_to_num(s.bk.to_numpy(), nan=1.0)
    o = OPEN.get(a)
    if o is not None:
        t = np.r_[-1, t]; bb = np.r_[o[2], bb]; bk = np.r_[o[3], bk]
    mid = (bb + bk) / 2; spr = bk - bb; two = (bb > 0) & (bk < 1) & (bk > bb)
    n = len(t)

    def state(q):
        j = np.searchsorted(t, q, side="right") - 1
        return j

    def ref_at(q):
        r = resol.get(a)
        if r and r[0] <= q:
            return r[1]
        if q >= 3600000:
            return None
        j = state(q)
        if j < 0 or not two[j] or spr[j] > 0.10:
            return None
        return float(mid[j])

    # thin-book share of trade notional
    for (tt, p, z, sd) in TRc.get(a, []):
        j = state(tt - 1)
        F["notional"] += p * z
        if j < 0 or not two[j] or spr[j] > 0.05 or not (0.05 <= mid[j] <= 0.95):
            F["notional_thin"] += p * z
    book = None
    # ---------- events ----------
    last = -10**12
    for i in range(n):
        if t[i] < 0 or not two[i] or spr[i] > 0.10:
            continue
        j = state(t[i] - 5000)
        if j < 0 or not two[j] or spr[j] > 0.05 or not (0.05 <= mid[j] <= 0.95):
            continue
        if abs(mid[i] - mid[j]) < 0.05 - 1e-9:
            continue
        if t[i] - last < 60000:
            continue
        k0 = max(state(t[i] - 35000), 0)
        seg = mid[k0:j + 1]
        if seg.max() - seg.min() > 0.02 + 1e-9:
            continue
        last = t[i]
        m0 = mid[j]; sg = 1.0 if mid[i] > m0 else -1.0
        hits = [x for x in range(j + 1, i + 1) if sg * (mid[x] - m0) >= 0.01 - 1e-9]
        t0 = int(t[hits[0]]) if hits else int(t[i])
        if not (40000 <= t0 < 3000000):
            continue
        F["events"] += 1
        if book is None:
            book = Book(a)
        res_t = resol[a][0] if a in resol else 10**12
        # auditor's event-follower (no future): at tdet + 5 s + L buy the move-direction side at <= best price at detection + 0.01
        mk = ref_at(int(t[i]) + 600000)
        q = int(t[i]) + int((5 + L) * 1000)
        if mk is not None and q < res_t:
            bids, asks = book.at(q)
            lim = bk[i] + 0.01 if sg > 0 else bb[i] - 0.01
            lv = sorted([(p, z) for p, z in asks.items() if p <= lim + 1e-9]) if sg > 0 else \
                sorted([(1 - p, z) for p, z in bids.items() if p >= lim - 1e-9])
            budget = 50.0; sh = 0.0; cost = 0.0; fee = 0.0
            for c_, z in lv:
                if budget <= 1e-9:
                    break
                x = min(z, budget / max(c_, 1e-6)); budget -= x * c_; sh += x; cost += x * c_; fee += x * rate * c_ * (1 - c_)
            val = mk if sg > 0 else 1 - mk
            pnl = sh * val - cost - fee
            F["ef_n"] += 1; F["ef_filled"] += int(sh > 0); F["ef_pnl"] += pnl; F["ef_pnl_list"].append(round(pnl, 4))
        ref = ref_at(t0 + 600000)
        if ref is None:
            F["noref"] += 1; continue
        conf = sg * (ref - m0) >= 0.5 * abs(mid[i] - m0)
        F["events_list"].append([t0, int(t[i]), round(float(m0), 4), sg, ref, bool(conf)])
        if not conf:
            F["rev"] += 1; continue
        F["conf"] += 1
        # replay check
        for q in (t0, t0 + 5000):
            if q >= res_t:
                continue
            bids, asks = book.at(q)
            jj = state(q)
            rb = max(bids) if bids else 0.0; ra = min(asks) if asks else 1.0
            F["chk_n"] += 1; F["chk_full"] += int(abs(rb - bb[jj]) < 1e-6 and abs(ra - bk[jj]) < 1e-6)

        def stale(q):
            if q >= res_t:
                return []
            bids, asks = book.at(q)
            out_ = []
            if sg > 0:
                for p, z in asks.items():
                    pr = ref - p - rate * p * (1 - p)
                    if p <= ref - 0.02 + 1e-9 and pr > 0:
                        out_.append((p, z, pr))
            else:
                for p, z in bids.items():
                    pr = p - ref - rate * p * (1 - p)
                    if p >= ref + 0.02 - 1e-9 and pr > 0:
                        out_.append((1 - p, z, pr))
            return sorted(out_)
        for d in (0, 1, 2, 5, 30, 60):
            F["stale"][d] += sum(z * pr for c_, z, pr in stale(t0 + d * 1000))
        budget = 50.0; g = 0.0
        for c_, z, pr in stale(t0 + int((5 + L) * 1000)):
            if budget <= 1e-9:
                break
            x = min(z, budget / max(c_, 1e-6)); budget -= x * c_; g += x * pr
        F["ub50_5"] += g; F["ub50_5_list"].append(round(g, 4))
    # ---------- real-time two-print follower ----------
    arr = TRc.get(a, [])
    lastt = -10**12
    for k, (tau, p, z, sd) in enumerate(arr):
        if not (40000 <= tau < 3000000) or tau - lastt < 60000:
            continue
        j = state(tau - 5000)
        if j < 0 or not two[j] or spr[j] > 0.05 or not (0.05 <= mid[j] <= 0.95):
            continue
        m0 = mid[j]
        if abs(p - m0) < 0.05 - 1e-9:
            continue
        sg = 1.0 if p > m0 else -1.0
        k0 = max(state(tau - 35000), 0)
        if mid[k0:j + 1].max() - mid[k0:j + 1].min() > 0.02 + 1e-9:
            continue
        if not any(sg * (arr[q][1] - m0) >= 0.05 - 1e-9 for q in range(k - 1, -1, -1) if arr[q][0] >= tau - 3000):
            continue
        lastt = tau
        F["rt_n"] += 1
        mk = ref_at(tau + 600000)
        if mk is None:
            continue
        if book is None:
            book = Book(a)
        res_t = resol[a][0] if a in resol else 10**12
        q = tau + int((5 + L) * 1000)
        if q >= res_t:
            continue
        bids, asks = book.at(q)
        lv = sorted([(pp, zz) for pp, zz in asks.items() if pp <= p + 0.01 + 1e-9]) if sg > 0 else \
            sorted([(1 - pp, zz) for pp, zz in bids.items() if pp >= p - 0.01 - 1e-9])
        budget = 50.0; sh = 0.0; cost = 0.0; fee = 0.0
        for c_, zz in lv:
            if budget <= 1e-9:
                break
            x = min(zz, budget / max(c_, 1e-6)); budget -= x * c_; sh += x; cost += x * c_; fee += x * rate * c_ * (1 - c_)
        val = mk if sg > 0 else 1 - mk
        F["rt_filled"] += int(sh > 0); F["rt_pnl"] += sh * val - cost - fee
    # ---------- auditor diagnostic: relaxed events (thin books, tails, slow drifts) ----------
    try:
        F.setdefault("rx_n", 0); F.setdefault("rx_proto_like", 0); F.setdefault("rx_stale60_5", 0.0)
        F.setdefault("rx_ef_n", 0); F.setdefault("rx_ef_pnl", 0.0); F.setdefault("rx_ef_list", [])
        lastr = -10**12
        for i in range(n):
            if t[i] < 40000 or t[i] >= 3000000 or not two[i] or spr[i] > 0.20 or t[i] - lastr < 60000:
                continue
            j = state(t[i] - 60000)
            if j < 0 or not two[j] or spr[j] > 0.20 or not (0.02 <= mid[j] <= 0.98):
                continue
            if abs(mid[i] - mid[j]) < 0.05 - 1e-9:
                continue
            lastr = t[i]
            sg = 1.0 if mid[i] > mid[j] else -1.0
            F["rx_n"] += 1
            if book is None:
                book = Book(a)
            res_t = resol[a][0] if a in resol else 10**12
            r60 = ref_at(int(t[i]) + 60000)
            q = int(t[i]) + int((5 + L) * 1000)
            if r60 is not None and q < res_t and sg * (r60 - mid[j]) > 0:
                bids, asks = book.at(q)
                if sg > 0:
                    F["rx_stale60_5"] += sum(z * (r60 - p - rate * p * (1 - p)) for p, z in asks.items()
                                             if p <= r60 - 0.02 and r60 - p - rate * p * (1 - p) > 0)
                else:
                    F["rx_stale60_5"] += sum(z * (p - r60 - rate * p * (1 - p)) for p, z in bids.items()
                                             if p >= r60 + 0.02 and p - r60 - rate * p * (1 - p) > 0)
            mk = ref_at(int(t[i]) + 600000)
            if mk is not None and q < res_t:
                bids, asks = book.at(q)
                lim = bk[i] + 0.01 if sg > 0 else bb[i] - 0.01
                lv = sorted([(p, z) for p, z in asks.items() if p <= lim + 1e-9]) if sg > 0 else \
                    sorted([(1 - p, z) for p, z in bids.items() if p >= lim - 1e-9])
                budget = 50.0; sh = 0.0; cost = 0.0; fee = 0.0
                for c_, z in lv:
                    if budget <= 1e-9:
                        break
                    x = min(z, budget / max(c_, 1e-6)); budget -= x * c_; sh += x; cost += x * c_; fee += x * rate * c_ * (1 - c_)
                val = mk if sg > 0 else 1 - mk
                F["rx_ef_n"] += 1; F["rx_ef_pnl"] += sh * val - cost - fee; F["rx_ef_list"].append(round(sh * val - cost - fee, 4))
    except Exception as ex_:
        F["rx_err"] = str(ex_)

out["fam"] = res_fam
json.dump(out, open(out_path, "w"), default=float)
print(tag, {f: (v["markets"], v["events"], v["conf"], round(v["stale"][5], 1), round(v["ub50_5"], 1), v["rt_n"], round(v["rt_pnl"], 1),
               v["ef_n"], round(v["ef_pnl"], 1)) for f, v in res_fam.items()})
