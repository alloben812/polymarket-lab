"""Auditor's independent replay of lead 1 on one archive hour (does not import the author's code).
usage: python3 -I ahour.py <raw_hour_dir> <gamma_jsonl> <btc_npz> <out_json>

Own choices (written before comparing with the author's per-hour results):
- Book: every row of the hour's BTC 5m markets (opening_state, then `book` snapshots and `price_change` rows) applied
  in RECEIVE order (timestamp + recv_lag_ms; ties by venue timestamp). A snapshot replaces that token's book.
  (The author orders by venue timestamp; a different construction on purpose.)
- Both tokens are replayed when present. The favourite is bought through its own asks when its token has price
  changes in the hour, else through the other token's bids at 1 - price.
- Model: own code of the frozen formula of pmlab/fair.py (defaults: K = mean close (t0-60, t0], sigma = rms of the
  900 1 s log returns ending at s, x 1.3, averaging window 60 s), inputs Binance 1 s closes of seconds <= s only.
- Rule: s in [t1-61, t1-3]; t_d = s + 1.15 s; f_s, f_{s-2} >= 0.99 same favourite; |EA-K| >= 18.63 on both;
  ask(t_d) in [0.50, min(f)-0.02]; FAK walk at t_d + 1.0 s up to 10 USD of notional, fee 0.05 p(1-p) per share;
  shares < orderMinSize (5 if absent) = below_min; nothing = missed; market_resolved received before the fill = resolved.
  Repeat on later seconds until filled.
- Diagnostics per decision: recorded best_bid_ask row of each token at t_d and at the fill, trade prints
  (last_trade_price) of the market within +-10 s of the fill.
"""
import sys, os, glob, json, math, bisect
import numpy as np
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
import datetime as dt

hour_dir, gam_p, npz_p, out_p = sys.argv[1:5]
tag = os.path.basename(hour_dir.rstrip("/"))
H0 = int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp())

# ---- markets of the hour from the auditor's gamma pull
MK = {}
for ln in open(gam_p):
    r = json.loads(ln)
    s = r["slug_asked"]; t0 = int(s.rsplit("-", 1)[1])
    if H0 <= t0 < H0 + 3600 and r["m"] and r["m"].get("conditionId"):
        m = r["m"]
        toks = json.loads(m["clobTokenIds"]); outs = json.loads(m["outcomes"]); op = json.loads(m["outcomePrices"] or "[]")
        ui = outs.index("Up")
        MK[bytes.fromhex(m["conditionId"][2:])] = dict(slug=s, t0=t0, up=int(toks[ui]), dn=int(toks[1 - ui]),
                                                     up_res=float(op[ui]) if op else None,
                                                     minsize=float(m.get("orderMinSize") or 5))
CIDS = list(MK)

# ---- read rows
def levels(lst):
    return {round(float(x["price"]), 4): float(x["size"]) for x in (lst or []) if float(x["size"]) > 0}

ev = {}  # token int -> list of (recv_ms, ts_ms, kind, payload)
bba = {}  # token -> list of (recv_ms, bb, bk)
trades = {}  # market -> list of (recv_ms, token, price, size)
resolved = {}
op = pq.read_table(glob.glob(f"{hour_dir}/*.opening_state.parquet")[0], columns=["market", "asset_id", "bids", "asks"],
                   filters=[("market", "in", CIDS)]).to_pylist()
for r in op:
    a = int.from_bytes(r["asset_id"], "big")
    ev.setdefault(a, []).append((-10**15, -10**15, 0, (levels(r["bids"]), levels(r["asks"]))))
files = [f for f in sorted(glob.glob(f"{hour_dir}/{tag}.crypto*.parquet"))]
cols = ["event_type", "timestamp", "recv_lag_ms", "market", "asset_id", "best_bid", "best_ask", "price", "size", "side"]
nrows = 0
for f in files:
    t = pq.read_table(f, columns=cols, filters=[("market", "in", CIDS)])
    nrows += t.num_rows
    et = t["event_type"].cast(pa.string()).to_numpy(zero_copy_only=False)
    ts = t["timestamp"].cast(pa.int64()).to_numpy()
    rv = ts + t["recv_lag_ms"].to_numpy()
    mk = t["market"].cast(pa.binary()).to_pylist(); aa = t["asset_id"].cast(pa.binary()).to_pylist()
    pr = pc.cast(t["price"], pa.float64()).to_numpy(zero_copy_only=False)
    sz = pc.cast(t["size"], pa.float64()).to_numpy(zero_copy_only=False)
    bb = pc.cast(t["best_bid"], pa.float64()).to_numpy(zero_copy_only=False)
    bk = pc.cast(t["best_ask"], pa.float64()).to_numpy(zero_copy_only=False)
    sd = t["side"].to_numpy(zero_copy_only=False)
    for i in range(len(et)):
        e = et[i]
        if e == "price_change":
            a = int.from_bytes(aa[i], "big")
            ev.setdefault(a, []).append((int(rv[i]), int(ts[i]), 1, (sd[i] == "BUY", round(pr[i], 4), sz[i])))
        elif e == "best_bid_ask":
            bba.setdefault(int.from_bytes(aa[i], "big"), []).append((int(rv[i]), bb[i], bk[i]))
        elif e == "last_trade_price":
            trades.setdefault(mk[i], []).append((int(rv[i]), int.from_bytes(aa[i], "big"), pr[i], sz[i], sd[i]))
        elif e == "market_resolved":
            resolved[mk[i]] = min(resolved.get(mk[i], 1 << 62), int(rv[i]))
    del t
    tb = pq.read_table(f, columns=["event_type", "timestamp", "recv_lag_ms", "asset_id", "bids", "asks"],
                       filters=[("market", "in", CIDS), ("event_type", "=", "book")])
    for r in tb.to_pylist():
        tsm = int(r["timestamp"].timestamp() * 1000 + 0.5)
        ev.setdefault(int.from_bytes(r["asset_id"], "big"), []).append(
            (tsm + int(r["recv_lag_ms"]), tsm, 0, (levels(r["bids"]), levels(r["asks"]))))
    del tb

# ---- Binance + own model
Z = np.load(npz_p); bt, bc = Z["t"], Z["c"]
base = H0 - 2 * 86400
dense = np.full(4 * 86400, np.nan)
m_ = (bt >= base) & (bt < base + 4 * 86400)
dense[bt[m_] - base] = bc[m_]
for i in range(1, len(dense)):  # previous close for a second without trades (dumps are complete in practice)
    if dense[i] != dense[i]:
        dense[i] = dense[i - 1]
lr = np.diff(np.log(dense), prepend=np.nan)  # lr[i] = log p[i] - log p[i-1]


def P(s):
    return dense[s - base]


def model(s, t0):
    S = P(s); i = s - base
    K = float(np.mean(dense[t0 - 59 - base: t0 + 1 - base]))
    sig = math.sqrt(float(np.sum(lr[i - 899: i + 1] ** 2)) / 900) * 1.3
    ta, te = t0 + 240, t0 + 300
    if s <= ta:
        mean = S; var = (sig * S) ** 2 * ((ta - s) + 20.0)
    else:
        e, r = s - ta, te - s
        sofar = float(np.mean(dense[ta + 1 - base: s + 1 - base]))
        mean = (e / 60) * sofar + (r / 60) * S
        var = ((r / 60) * sig * S) ** 2 * (r / 3.0)
    f = 0.5 * (1 + math.erf((mean - K) / math.sqrt(max(var, 1e-12)) / math.sqrt(2)))
    return f, mean, K


# ---- book replay in receive order, sampled at query times
def replay(a, queries):
    """queries: sorted absolute ms. Returns {q: (bids dict copy, asks dict copy)}."""
    E = sorted(ev.get(a, []), key=lambda x: (x[0], x[1], x[2]))
    bids, asks = {}, {}
    out = {}; j = 0
    for q in queries:
        while j < len(E) and E[j][0] <= q:
            _, _, k, pl = E[j]
            if k == 0:
                bids, asks = dict(pl[0]), dict(pl[1])
            else:
                buy, p, z = pl
                d = bids if buy else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
            j += 1
        out[q] = (dict(bids), dict(asks))
    return out


def rec_at(a, q):
    L = bba.get(a)
    if not L:
        return None
    k = bisect.bisect_right(L, (q, 9e9, 9e9)) - 1
    return L[k][1:] if k >= 0 else None


for a in bba:
    bba[a].sort()
out = {"tag": tag, "rows": nrows, "windows": [], "decisions": [], "match_dec": [0, 0], "match_fill": [0, 0]}
for cid, M in sorted(MK.items(), key=lambda x: x[1]["t0"]):
    t0 = M["t0"]; t1 = t0 + 300
    npc = {tok: sum(1 for x in ev.get(tok, []) if x[2] == 1) for tok in (M["up"], M["dn"])}
    w = {"slug": M["slug"], "npc_up": npc[M["up"]], "npc_dn": npc[M["dn"]], "c123": 0, "decisions": 0, "filled": False}
    out["windows"].append(w)
    if npc[M["up"]] == 0 and npc[M["dn"]] == 0:
        w["status"] = "no_book"; continue
    secs = range(t1 - 61, t1 - 2)
    qs = sorted({s * 1000 + 1150 for s in secs} | {s * 1000 + 2150 for s in secs})
    R = {tok: replay(tok, qs) for tok in (M["up"], M["dn"]) if npc[tok] > 0}
    mod = {s: model(s, t0) for s in range(t1 - 63, t1 - 2)}
    rq = resolved.get(cid)
    for s in secs:
        f1u, ea1, K = mod[s]; f2u, ea2, _ = mod[s - 2]
        fav_up = f1u >= 0.5
        if (f2u >= 0.5) != fav_up:
            continue
        f1 = f1u if fav_up else 1 - f1u; f2 = f2u if fav_up else 1 - f2u
        if f1 < 0.99 or f2 < 0.99 or abs(ea1 - K) < 18.63 or abs(ea2 - K) < 18.63:
            continue
        w["c123"] += 1
        fav = M["up"] if fav_up else M["dn"]; oth = M["dn"] if fav_up else M["up"]

        def ladder(q):
            if fav in R:
                return sorted(R[fav][q][1].items()), "own"
            return sorted((round(1 - p, 4), z) for p, z in R[oth][q][0].items()), "mirror"
        qd = s * 1000 + 1150; qf = qd + 1000
        lad, how = ladder(qd)
        for tok in R:  # replay match at decision moments (every c123 second)
            rc = rec_at(tok, qd)
            if rc is not None:
                b, k = R[tok][qd]
                rb = max(b) if b else 0.0; rk = min(k) if k else 1.0
                ok = abs(rb - (rc[0] if rc[0] == rc[0] else 0.0)) < 1e-6 and abs(rk - (rc[1] if rc[1] == rc[1] else 1.0)) < 1e-6
                out["match_dec"][0] += int(ok); out["match_dec"][1] += 1
        if not lad:
            continue
        ask = lad[0][0]; lim = min(f1, f2) - 0.02
        if not (0.50 - 1e-9 <= ask <= lim + 1e-9):
            continue
        w["decisions"] += 1
        d = {"slug": M["slug"], "s": s, "sec_to_end": t1 - s, "fav": "Up" if fav_up else "Down", "how": how,
             "f_s": f1, "f_s2": f2, "ea_s": ea1, "ea_s2": ea2, "K": K, "ask_td": ask, "limit": lim}
        if rq is not None and qf >= rq:
            d.update(status="resolved")
        else:
            lad2, _ = ladder(qf)
            left = 10.0; sh = cost = fee = 0.0
            for p, z in lad2:
                if p > lim + 1e-9 or left <= 1e-9:
                    break
                take = min(z, left / p); sh += take; cost += take * p; fee += 0.05 * p * (1 - p) * take; left -= take * p
            st = "missed" if sh <= 0 else ("filled" if sh + 1e-9 >= M["minsize"] else "below_min")
            d.update(status=st, shares=sh, avg=(cost / sh if sh else None), notional=cost, fee=fee,
                     ask_fill=(lad2[0][0] if lad2 else None))
            for tok in R:
                rc = rec_at(tok, qf)
                if rc is not None:
                    b, k = R[tok][qf]
                    rb = max(b) if b else 0.0; rk = min(k) if k else 1.0
                    ok = abs(rb - (rc[0] if rc[0] == rc[0] else 0.0)) < 1e-6 and abs(rk - (rc[1] if rc[1] == rc[1] else 1.0)) < 1e-6
                    out["match_fill"][0] += int(ok); out["match_fill"][1] += 1
            TR = trades.get(cid, [])
            near = [x for x in TR if abs(x[0] - qf) <= 10000]
            # a print is "at or below our limit for the favourite" if on the favourite token at <= lim, or on the
            # other token at >= 1 - lim
            okp = [x for x in near if (x[1] == fav and x[2] <= lim + 1e-9) or (x[1] == oth and x[2] >= 1 - lim - 1e-9)]
            d.update(prints_10s=len(near), prints_ok_10s=len(okp), prints_ok_after=sum(1 for x in okp if x[0] >= qf),
                     shares_ok_10s=float(sum(x[3] for x in okp)))
            if st == "filled" and M["up_res"] in (0.0, 1.0):
                won = M["up_res"] if fav_up else 1 - M["up_res"]
                d.update(won=won, result=sh * won - cost - fee)
        out["decisions"].append(d)
        if d["status"] == "filled":
            w["filled"] = True
            break
json.dump(out, open(out_p, "w"))
nd = out["decisions"]
print(tag, "rows", nrows, "windows", len(out["windows"]), "c123", sum(w["c123"] for w in out["windows"]), "dec", len(nd),
      "filled", sum(d["status"] == "filled" for d in nd), "match_dec", out["match_dec"], "match_fill", out["match_fill"], flush=True)
