"""Auditor's own replay of the hash-fixed sample hours (RND1-04). Does not import the executor's code.
Reads the extracted npz rows directly with numpy, replays the side token's book in arrival (receive-time) order,
finds events, guard, the order-moment book, and the 50 / 500 USD fills. Writes audit/out_sample_events.csv."""
import json, pickle, sys
import numpy as np, pandas as pd

D = "/home/user/polymarket-lab/data/r04_goal_settled_legs/"
hours = json.load(open("/home/user/polymarket-lab/studies/gaps/round1/r04_goal_settled_legs/audit/sample_hours.json"))["hours"] if len(sys.argv) < 2 else sys.argv[1].split(",")
OUT = "out_sample_events.csv" if len(sys.argv) < 3 else sys.argv[2]
M = pd.read_parquet(D + "markets_r04.parquet", columns=["slug", "event", "ltype", "start", "result0", "fee_rate", "closed"])
start_ms = (M.start.astype("int64") // 1000).to_numpy()  # us -> ms
H = 3600000


def load(tag):
    zz = np.load(D + "ext/%s.npz" % tag)
    z = {k: zz[k] for k in zz.files}
    meta = pickle.loads(z["meta"].tobytes())
    return z, meta


def book_events(z, meta, a):
    """List of (recv, venue_ts, ordinal, kind, payload) for asset code a."""
    h0 = meta["h0"]
    ev = []
    m = z["pc_a"] == a
    for ts, lag, p, s, b, o in zip(z["pc_ts"][m], z["pc_lag"][m], z["pc_p"][m], z["pc_z"][m], z["pc_b"][m], z["pc_o"][m]):
        ev.append((int(ts) + h0 + int(lag), int(ts) + h0, int(o), 1, (int(p), float(s), int(b))))
    sa = z["sn_a"]
    if len(sa):
        bl = z["bl"]; al = z["al"]
        bs = np.concatenate([[0], np.cumsum(bl)]); as_ = np.concatenate([[0], np.cumsum(al)])
        for i in np.nonzero(sa == a)[0]:
            bids = {int(p): float(s) for p, s in zip(z["bp"][bs[i]:bs[i + 1]], z["bz"][bs[i]:bs[i + 1]]) if s > 0}
            asks = {int(p): float(s) for p, s in zip(z["ap"][as_[i]:as_[i + 1]], z["az"][as_[i]:as_[i + 1]]) if s > 0}
            ev.append((int(z["sn_ts"][i]) + h0 + int(z["sn_lag"][i]), int(z["sn_ts"][i]) + h0, int(z["sn_o"][i]), 0, (bids, asks)))
    ev.sort(key=lambda e: (e[0], e[1], e[2]))
    return ev


class Book:
    def __init__(self, op):
        self.b = {int(round(p * 10000)): s for p, s in op[0].items()} if op else {}
        self.a = {int(round(p * 10000)): s for p, s in op[1].items()} if op else {}

    def apply(self, e):
        if e[3] == 0:
            self.b = dict(e[4][0]); self.a = dict(e[4][1])
        else:
            p, s, buy = e[4]
            d = self.b if buy else self.a
            if s > 0:
                d[p] = s
            else:
                d.pop(p, None)

    def bb(self):
        return max(self.b) / 1e4 if self.b else 0.0

    def ba(self):
        return min(self.a) / 1e4 if self.a else None

    def snap(self):
        return dict(self.b), dict(self.a)


def fill(asks, budget, cap):
    sh = cost = 0.0
    for p in sorted(asks):
        if p / 1e4 > cap + 1e-12:
            break
        px = p / 1e4
        take = min(asks[p], (budget - cost) / px)
        sh += take; cost += take * px
        if cost >= budget - 1e-9:
            break
    return sh, cost


rows = []
for tag in hours:
    z, meta = load(tag)
    g0 = meta["h0"]; g1 = g0 + H
    assets_present = set(np.unique(z["pc_a"]).tolist()) | set(np.unique(z["sn_a"]).tolist()) | set(np.unique(z["bba_a"]).tolist()) | set(meta["open"].keys())
    cand = np.nonzero((start_ms < g1) & (start_ms + 3 * H > g0))[0]
    n_tok1 = 0
    for i in cand:
        a = 2 * int(i)
        if (a + 1) in assets_present and a not in assets_present:
            n_tok1 += 1
        ev = book_events(z, meta, a)
        op = meta["open"].get(a)
        if not ev and op is None:
            rows.append(dict(m=int(i), slug=M.slug.iat[i], tag=tag, status="no_data")); continue
        bk = Book(op)
        ws, we = max(int(start_ms[i]), g0), min(int(start_ms[i]) + 3 * H, g1)
        if ws >= we:
            rows.append(dict(m=int(i), slug=M.slug.iat[i], tag=tag, status="no_window")); continue
        k = 0
        while k < len(ev) and ev[k][0] <= ws:
            bk.apply(ev[k]); k += 1
        tb = None
        if bk.bb() >= 0.97 - 1e-9:
            if start_ms[i] < g0:
                rows.append(dict(m=int(i), slug=M.slug.iat[i], tag=tag, status="left_settled")); continue
            tb = ws
        while tb is None and k < len(ev) and ev[k][0] < we:
            bk.apply(ev[k])
            if bk.bb() >= 0.97 - 1e-9:
                tb = ev[k][0]
            k += 1
        if tb is None:
            rows.append(dict(m=int(i), slug=M.slug.iat[i], tag=tag, status="no_crossing")); continue
        tg, q = tb + 180000, tb + 181000
        if q > g1:
            rows.append(dict(m=int(i), slug=M.slug.iat[i], tag=tag, status="right_censored", t_b=tb)); continue
        # replay forward from scratch to tg and q (same arrival order)
        bk = Book(op); k = 0
        while k < len(ev) and ev[k][0] <= tg:
            bk.apply(ev[k]); k += 1
        bid_g = bk.bb()
        while k < len(ev) and ev[k][0] <= q:
            bk.apply(ev[k]); k += 1
        b, aa = bk.snap()
        r = dict(m=int(i), slug=M.slug.iat[i], event=M.event.iat[i], ltype=M.ltype.iat[i], tag=tag, status="event", t_b=tb,
                 left_open=bool(start_ms[i] < g0), bid_guard=bid_g, guard=bid_g >= 0.97 - 1e-9, bid_q=bk.bb(), ask_q=bk.ba(),
                 depth99=sum(p / 1e4 * s for p, s in aa.items() if p <= 9900), result0=M.result0.iat[i], rate=M.fee_rate.iat[i],
                 n_rows_pm30=sum(1 for e in ev if q - 30000 <= e[0] <= q + 30000))
        for B in (50, 500):
            for cap in (0.99, 0.995):
                sh, cost = fill(aa, B, cap)
                # fee per level: rate * p * (1-p) per share
                fee = 0.0; left = B;
                for p in sorted(aa):
                    px = p / 1e4
                    if px > cap + 1e-12 or left <= 1e-9:
                        break
                    t = min(aa[p], left / px); fee += r["rate"] * px * (1 - px) * t; left -= t * px
                r["b%d_c%s_sh" % (B, cap)] = sh; r["b%d_c%s_cost" % (B, cap)] = cost; r["b%d_c%s_fee" % (B, cap)] = fee
                r["b%d_c%s_net" % (B, cap)] = (sh * r["result0"] - cost - fee) if sh > 0 else 0.0
        rows.append(r)
    print(tag, "candidates", len(cand), "markets with token1 rows only", n_tok1, flush=True)
out = pd.DataFrame(rows)
out.to_csv("/home/user/polymarket-lab/studies/gaps/round1/r04_goal_settled_legs/audit/" + OUT, index=False)
print(out.status.value_counts())
