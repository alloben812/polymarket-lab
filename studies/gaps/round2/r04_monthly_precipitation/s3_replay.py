"""Replay the extracted archive hours and find takeable levels (NOTES_IMPL.md, round1/r05 conventions).
Output: data/.../takes.csv (one row per taken level), data/.../evals.csv (one row per evaluation time), data/.../windows.csv.
Run: python3 -I s3_replay.py"""
import json, csv, pickle, glob, os, bisect, datetime as dt, collections
import numpy as np
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
FEE = 0.01
Q_MAX = 985          # thousandths
LEGS = list(csv.DictReader(open(D + "markets_extract.csv")))      # row index = market code
MID2ROW = {r["mid"]: i for i, r in enumerate(LEGS)}
GAMMA = {r["mid"]: r for r in csv.DictReader(open(D + "legs.csv"))}
PLAN = json.load(open(D + "hours_plan.json"))
WIN = PLAN["windows"]

def P(s):
    if not s: return None
    s = s.replace(" ", "T")
    if "+" not in s[10:] and not s.endswith("Z"): s += "+00:00"
    return dt.datetime.fromisoformat(s)
def ms(t): return int(t.timestamp() * 1000)

HOURS = {}
for f in sorted(glob.glob(D + "ex/*.pkl")):
    d = pickle.load(open(f, "rb")); HOURS[d["tag"]] = d
print("hours loaded", len(HOURS))

def rnd(p): return int(round(float(p) * 1000))

# stored asset per leg: more price_change rows (across fetched hours)
pcn = collections.Counter()
for d in HOURS.values():
    pcm = d["pc"]
    if pcm.shape[1]:
        for a in pcm[2].astype(int): pcn[a] += 1
def stored(m):
    return 1 if pcn[2 * m + 1] > pcn[2 * m] else 0   # 0: YES token stored, 1: NO token stored

def to_yes(prices, sizes, st, side):
    """stored-token level (price thousandths, side 'bid'/'ask') -> YES terms"""
    if st == 0: return prices, side
    return 1000 - prices, ("ask" if side == "bid" else "bid")

class Leg:
    """Replay of one leg in one hour in YES terms. Levels: dict price(int thousandths) -> size, for bids and asks."""
    def __init__(self, d, m):
        self.m = m; self.st = stored(m); a = 2 * m + self.st
        self.known = False
        self.bids = {}; self.asks = {}
        op = d["open"].get(a)
        if op is None:
            # mirrored other token
            op2 = d["open"].get(2 * m + (1 - self.st))
            if op2 is not None:
                self.known = True; self.st_open_mirror = True
                self._load(op2, flip=True)
        else:
            self.known = True; self._load(op, flip=False)
        ev = []
        pcm = d["pc"]
        if pcm.shape[1]:
            sel = pcm[2].astype(int) == a
            for ts, lag, ac, price, size, buy, ro in pcm[:, sel].T:
                ev.append((int(ts), 1, int(ro), "pc", int(lag), rnd(price), float(size), buy > 0.5))
        for (ts, lag, ro, ac, bl, al) in d["book"]:
            if ac == a:
                ev.append((int(ts), 0, int(ro), "bk", int(lag), bl, al, None))
        ev.sort(key=lambda e: (e[0], e[1], e[2]))
        rt = []; run = -1
        for e in ev:
            run = max(run, e[0] + e[4]); rt.append(run)
        self.ev = ev; self.rt = rt; self.i = 0
        bba = d["bba"]
        self.bba = []
        if bba.shape[1]:
            sel = bba[2].astype(int) == a
            for ts, lag, ac, bb, bk, ro in bba[:, sel].T:
                self.bba.append((int(ts + lag), int(ts), float(ro), rnd(bb), rnd(bk)))
            self.bba.sort()
        self.snap_rt = -1
        allrt = d["allrt"]
        self.rows_rt = np.sort(allrt[1][allrt[0].astype(int) == m]) if allrt.shape[1] else np.zeros(0)
        self.h0 = ms(dt.datetime.strptime(d["tag"], "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc))
    def _load(self, op, flip):
        bl, al, bb, bk = op
        for p, s in bl.items():
            if s > 0: self._put("bid", rnd(p), s, flip)
        for p, s in al.items():
            if s > 0: self._put("ask", rnd(p), s, flip)
    def _put(self, side, p, s, flip):
        if flip: p, side = 1000 - p, ("ask" if side == "bid" else "bid")
        (self.bids if side == "bid" else self.asks)[p] = s
    def apply(self, e):
        ts, kind = e[0], e[1]
        if e[3] == "bk":
            self.bids = {}; self.asks = {}
            for p, s in e[5].items():
                if s > 0: self._put("bid", rnd(p), s, self.st == 1)
            for p, s in e[6].items():
                if s > 0: self._put("ask", rnd(p), s, self.st == 1)
            self.known = True
        else:
            p, s, buy = e[5], e[6], e[7]
            side = "bid" if buy else "ask"
            if self.st == 1: p, side = 1000 - p, ("ask" if side == "bid" else "bid")
            tgt = self.bids if side == "bid" else self.asks
            if s > 0: tgt[p] = s
            else: tgt.pop(p, None)

def advance(leg, t_ms, on_zero=None, track=None):
    """apply events with receive time <= t_ms; track: dict {(side, price): minsize} updated after each event"""
    while leg.i < len(leg.ev) and leg.rt[leg.i] <= t_ms:
        before = ({p for p, s in leg.bids.items()}, {p for p in leg.asks})
        leg.apply(leg.ev[leg.i])
        if leg.ev[leg.i][3] == "bk": leg.snap_rt = leg.rt[leg.i]
        if on_zero is not None: on_zero(leg)
        if track is not None:
            for key in track:
                side, p = key
                sz = (leg.bids if side == "bid" else leg.asks).get(p, 0)
                if sz < track[key]: track[key] = sz
        leg.i += 1

def best(leg):
    bb = max(leg.bids) if leg.bids else 0
    ba = min(leg.asks) if leg.asks else 1000
    return bb, ba

def score(w, kind):
    op = GAMMA[w["mid"]]["op"]
    if op == '["1", "0"]': yes_won = True
    elif op == '["0", "1"]': yes_won = False
    else: return None
    return (yes_won is True) if kind == "winner" else (yes_won is False)   # label right?

take_rows = []; eval_rows = []; win_rows = []
taken_flag = {}      # (leg, side-key, price) -> last hour tag where flagged
hours_sorted = sorted(HOURS)
for wi, w in enumerate(WIN):
    m = MID2ROW[w["mid"]]
    t0 = P(w["t"]); close = P(w["close"]) if w["close"] else None
    if close is not None and t0 >= close:
        win_rows.append(dict(widx=wi, kind=w["kind"], ev=w["ev"], title=w["title"], decision_utc=w["t"], close_utc=w["close"], status="closed_before_decision", hours_fetched=0, evals=0))
        continue
    right = score(w, w["kind"])
    nev = nlive = 0; ntake = 0; hrs = []
    first = None
    # evaluation times: t0 + 60 s k, inside fetched hours, before close
    end = close if close is not None else t0 + dt.timedelta(days=3)
    hour_tags = [h for h in hours_sorted if h >= t0.strftime("%Y-%m-%dT%H") and P(h + ":00:00") < end]
    prev_tag_dt = None
    flags = {}
    for h in hour_tags:
        hd = P(h + ":00:00"); he = hd + dt.timedelta(hours=1)
        if prev_tag_dt is not None and hd - prev_tag_dt > dt.timedelta(hours=1): flags = {}
        prev_tag_dt = hd
        d = HOURS[h]
        leg = Leg(d, m)
        hrs.append(h)
        # evaluation points inside this hour
        k0 = 0
        ts = []
        k = 0
        while True:
            tt = t0 + dt.timedelta(seconds=60 * k)
            if tt >= he or tt >= end: break
            if tt >= hd: ts.append(tt)
            k += 1
        for tt in ts:
            t_ms = ms(tt)
            def zero_cb(L):
                for key in list(flags):
                    side, p = key
                    if (L.bids if side == "bid" else L.asks).get(p, 0) <= 0: del flags[key]
            advance(leg, t_ms - 5000, on_zero=zero_cb)
            # candidate levels
            if w["kind"] == "winner":
                cand = {("ask", p): s for p, s in leg.asks.items() if p <= Q_MAX and s > 0}
            else:
                cand = {("bid", p): s for p, s in leg.bids.items() if p >= 1000 - Q_MAX and s > 0}
            track = {k_: s for k_, s in cand.items()}
            advance(leg, t_ms, on_zero=zero_cb, track=track)
            bb, ba = best(leg)
            # liveness
            lat = [b for b in leg.bba if b[0] <= t_ms]
            ok_b = True
            if lat and lat[-1][0] > leg.snap_rt:
                ok_b = (lat[-1][3] == bb) and (lat[-1][4] == ba)
            rows_before = leg.rows_rt[(leg.rows_rt <= t_ms) & (leg.rows_rt >= t_ms - 1800000)]
            ok_c = len(rows_before) > 0 or (t_ms - leg.h0) <= 1800000
            live = bool(leg.known and ok_b and ok_c)
            nev += 1; nlive += live
            # taken
            tk_here = []
            for key, mn in track.items():
                side, p = key
                cur = (leg.bids if side == "bid" else leg.asks).get(p, 0)
                if mn <= 0 or cur <= 0: continue
                if key in flags: continue
                q = (p if side == "ask" else 1000 - p) / 1000.0
                size = float(mn)
                fee = FEE * q * (1 - q) * size
                if right is None: net = None; net_label = size * (1 - q) - fee
                else:
                    net = (size * (1 - q) - fee) if right else (-size * q - fee); net_label = size * (1 - q) - fee
                flags[key] = True
                tk_here.append(1)
                take_rows.append(dict(widx=wi, kind=w["kind"], ev=w["ev"], title=w["title"], mid=w["mid"], eval_utc=tt.isoformat(), price=q, size=size, gross_usd=size * q, fee=fee,
                                       label_right=right, net=net, net_at_label=net_label, live=live))
                ntake += 1
            if first is None:
                first = dict(t=tt.isoformat(), best_yes_bid=bb / 1000, best_yes_ask=ba / 1000, no_ask_best=(1000 - bb) / 1000 if bb > 0 else None, known=leg.known, live=live, n_bids=len(leg.bids), n_asks=len(leg.asks))
            eval_rows.append(dict(widx=wi, kind=w["kind"], ev=w["ev"], title=w["title"], eval_utc=tt.isoformat(), best_yes_bid=bb / 1000, best_yes_ask=ba / 1000, known=leg.known, live=live, bba_seen=bool(lat), bba_match=ok_b, rows_30min=ok_c, takes=len(tk_here)))
    win_rows.append(dict(widx=wi, kind=w["kind"], ev=w["ev"], title=w["title"], decision_utc=w["t"], close_utc=w["close"], status="evaluated" if nev else "no_book_in_fetched_hours",
                         hours_fetched=len(hrs), evals=nev, evals_live=nlive, takes=ntake, label_right=right, first_eval=json.dumps(first) if first else ""))

def dump(name, rows):
    if not rows: open(D + name, "w").write(""); return
    keys = []
    for r in rows:
        for k in r:
            if k not in keys: keys.append(k)
    with open(D + name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys); w.writeheader(); w.writerows(rows)
dump("takes.csv", take_rows); dump("evals.csv", eval_rows); dump("windows.csv", win_rows)
print("windows", len(win_rows), "evals", len(eval_rows), "takes", len(take_rows))
