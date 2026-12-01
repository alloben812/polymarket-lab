"""Windows -> legs -> account (NOTES_IMPL.frozen.md, "Legs"). Reads labels.csv (late = 0), ex/<hour>.pkl, tapes/<cid>.json.
Writes data/.../windows.csv (one row per labelled window) and out/ tables are made by tables.py."""
import csv, json, os, pickle, math, collections, sys
import numpy as np
from datetime import datetime, timezone
D = "../../../../data/r03_decided_earthquakes/"
NOCAP = len(sys.argv) > 1 and sys.argv[1] == "nocap"   # information line: no capital constraint (not the verdict run)
CAP, TAKER_USD, MAKER_USD, MIN_USD = (1e12 if NOCAP else 200.0), 50.0, 50.0, 5.0
ASK_MAX, BID_PX = 0.985, 0.97
ALIVE_S = 1800
G = list(csv.DictReader(open(D + "markets_extract.csv")))
MIDX = {r["cid"]: i for i, r in enumerate(G)}
labels = list(csv.DictReader(open(D + "labels.csv")))
W = [r for r in labels if r["late"] == "0"]
ms = lambda s: int(datetime.fromisoformat(s).astimezone(timezone.utc).timestamp() * 1000)
for r in W:
    r["q"] = ms(r["decision"]) + int(float(r["delay"] or 0) * 1000); r["close"] = ms(r["closed_time"])
    r["hour"] = datetime.fromtimestamp(r["q"] / 1000, timezone.utc).strftime("%Y-%m-%dT%H")
W.sort(key=lambda r: (r["q"], r["cid"]))

class Hour:
    def __init__(self, tag):
        self.tag = tag
        self.ex = pickle.load(open(D + f"ex/{tag}.pkl", "rb"))
        e = self.ex
        self.h0 = int(datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc).timestamp() * 1000)
        self.PCH, self.BBA, self.BOOK, self.OPEN, self.ALL = e["pc"], e["bba"], e["book"], e["open"], e["allrt"]
        cnt = collections.Counter()
        for a in self.PCH[2].astype(np.int64): cnt[a] += 1_000_000
        for b in self.BOOK: cnt[b[3]] += 1000
        for a in self.BBA[2].astype(np.int64): cnt[a] += 1
        self.cnt = cnt
        self.cache = {}
    def canon(self, m):
        a0, a1 = 2 * m, 2 * m + 1
        return a1 if self.cnt.get(a1, 0) > self.cnt.get(a0, 0) else a0
    def has(self, m):
        return any(a in self.OPEN or self.cnt.get(a, 0) for a in (2 * m, 2 * m + 1))
    def alive(self, m, q):
        mm = self.ALL[0].astype(np.int64) == m
        rt = self.ALL[1][mm]
        lo = max(self.h0, q - ALIVE_S * 1000)
        if ((rt >= lo) & (rt <= q)).any(): return True
        return (q - self.h0) <= ALIVE_S * 1000 and (2 * m in self.OPEN or 2 * m + 1 in self.OPEN)
    def book_at(self, a, q):
        """state of stored asset a at receive time q (copy of Book.at of soccer_follow_books/compute.py)"""
        o = self.OPEN.get(a)
        bs = sorted([b for b in self.BOOK if b[3] == a], key=lambda b: (b[0], b[2]))
        el = [b for b in bs if b[0] + b[1] <= q]
        if el:
            b = el[-1]; sts = b[0]; bids = dict(b[4]); asks = dict(b[5])
        else:
            sts = self.h0
            bids, asks = (dict(o[0]), dict(o[1])) if o else ({}, {})
        m = self.PCH[2].astype(np.int64) == a
        c = self.PCH[:, m]
        if c.shape[1]:
            oo = np.lexsort((c[6], c[0])); c = c[:, oo]
            rt = (c[0] + c[1]).astype(np.int64)
            for ts_, p, z, b_, r_ in zip(c[0], c[3], c[4], c[5], rt):
                if ts_ >= sts and r_ <= q:
                    d = bids if b_ > 0.5 else asks
                    if z > 0: d[p] = z
                    else: d.pop(p, None)
        return bids, asks
    def recorded(self, a, q):
        ob = (self.OPEN[a][2], self.OPEN[a][3]) if a in self.OPEN else (0.0, 1.0)
        mb = self.BBA[2].astype(np.int64) == a
        r = self.BBA[:, mb]
        bb, bk = ob
        if r.shape[1]:
            rt = (r[0] + r[1]).astype(np.int64); oo = np.lexsort((r[5], rt)); 
            ok = [i for i in oo if rt[i] <= q]
            if ok:
                i = ok[-1]; bb, bk = float(r[3][i]), float(r[4][i])
        return bb, bk

hours = {}
def hour(tag):
    if tag not in hours:
        hours[tag] = Hour(tag) if os.path.exists(D + f"ex/{tag}.pkl") else None
        if len(hours) > 3:
            hours.pop(next(iter(hours)))
    return hours[tag]

def tape(cid):
    fn = D + f"tapes/{cid}.json"
    return json.load(open(fn)) if os.path.exists(fn) else None

locks = []   # (release_ms, usd)
out = []
for r in W:
    row = dict(cid=r["cid"], event=r["event"], cls=r["cls"], question=r["question"][:80], label=r["label"], decision=r["decision"], closed=r["closed_time"], settled=r["settled"],
               window_h=r["window_h"], hour=r["hour"])
    q = r["q"]; m = MIDX[r["cid"]]
    hr = hour(r["hour"])
    row.update(book="missing", alive="", checked="", depth_usd="", best_ask="", best_bid="", tk_shares="", tk_cost="", tk_net="", mk_bid_ahead="", mk_size="", mk_fill="", mk_net="",
               mk_fill_r09="", mk_net_r09="", tape_rows="", tape_elig_cum="", note="")
    tp = tape(r["cid"])
    row["tape_rows"] = "" if tp is None or tp["rows"] is None else len(tp["rows"])
    win_asset = 2 * m if r["label"] == "Yes" else 2 * m + 1
    if hr is None or not hr.has(m):
        row["book"] = "no hour file" if hr is None else "market not in hour file"
        out.append(row); continue
    can = hr.canon(m)
    bids, asks = hr.book_at(can, q)
    if can != win_asset:
        bids, asks = {round(1 - p, 4): z for p, z in asks.items()}, {round(1 - p, 4): z for p, z in bids.items()}
    bids = {round(p, 4): z for p, z in bids.items()}; asks = {round(p, 4): z for p, z in asks.items()}
    rb, rk = hr.recorded(can, q)
    bb0, bk0 = max([p for p in (bids if can == win_asset else asks)] or [0.0]) if False else (None, None)
    # replay check in stored-asset terms
    sb, sa = hr.book_at(can, q)
    chk = (round(max(sb) if sb else 0.0, 4) == round(rb, 4)) and (round(min(sa) if sa else 1.0, 4) == round(rk, 4))
    row.update(book="ok", alive=int(hr.alive(m, q)), checked=int(chk))
    best_ask = min(asks) if asks else 1.0; best_bid = max(bids) if bids else 0.0
    row.update(best_ask=best_ask, best_bid=best_bid)
    lv = sorted([(p, z) for p, z in asks.items() if p <= ASK_MAX + 1e-9])
    row["depth_usd"] = round(sum(p * z for p, z in lv), 2)
    # capital
    locks = [(t, u) for t, u in locks if t > q]
    free = CAP - sum(u for t, u in locks)
    rate = float(r["fee_rate"] or 0.01)
    budget = min(TAKER_USD, free); cost = sh = fee = 0.0
    for p, z in lv:
        if budget - cost <= 1e-9: break
        take = min(z, (budget - cost) / p)
        if take <= 0: break
        sh += take; cost += take * p; fee += take * rate * p * (1 - p)
    won = 1.0   # the decided side wins by construction of the label; settlement checked separately (agree)
    agree = r["agree"] == "1"
    payout = sh * (1.0 if agree else 0.0)
    row.update(tk_shares=round(sh, 4), tk_cost=round(cost, 4), tk_net=round(payout - cost - fee, 4))
    if cost > 0:
        locks.append((r["close"], cost)); free -= cost
    # maker
    if best_ask > BID_PX + 1e-9 and free >= MIN_USD and tp is not None and tp["rows"] is not None:
        usd = min(MAKER_USD, free); size = usd / BID_PX
        ahead = bids.get(BID_PX, 0.0)
        win_tok = r["tok_yes"] if r["label"] == "Yes" else r["tok_no"]
        el = []
        for x in tp["rows"]:
            t_ms = x["ts"] * 1000
            if not (q < t_ms <= r["close"]): continue
            is_win = x["token"] == win_tok
            sells_winner = (is_win and x["side"] == "SELL") or ((not is_win) and x["side"] == "BUY")
            pw = x["price"] if is_win else 1 - x["price"]
            if sells_winner and pw <= BID_PX + 1e-9:
                el.append((t_ms, x["size"]))
        cum = sum(z for t, z in el)
        fill = min(size, max(0.0, cum - ahead)); fill_r09 = min(size, cum)
        mk_net = fill * ((1.0 if agree else 0.0) - BID_PX); mk_net_r09 = fill_r09 * ((1.0 if agree else 0.0) - BID_PX)
        row.update(mk_bid_ahead=round(ahead, 2), mk_size=round(size, 3), mk_fill=round(fill, 4), mk_net=round(mk_net, 4), mk_fill_r09=round(fill_r09, 4),
                   mk_net_r09=round(mk_net_r09, 4), tape_elig_cum=round(cum, 3))
        locks.append((r["close"], usd))
    else:
        row["note"] = ("maker not placed: best ask <= 0.97" if best_ask <= BID_PX + 1e-9 else "maker not placed: capital" if free < MIN_USD else "no tape")
    out.append(row)
fn = list(out[0].keys())
for o in out:
    for k in o:
        if k not in fn: fn.append(k)
with open(D + ("windows_nocap.csv" if NOCAP else "windows.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fn); w.writeheader(); w.writerows(out)
print(len(out), collections.Counter(o["book"] for o in out))
