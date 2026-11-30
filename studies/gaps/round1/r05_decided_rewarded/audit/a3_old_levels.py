# Auditor: level history of winner asks <= 0.985 on the old "polyv2" markets and pre-decision depth on dead US buckets.
import json, glob, datetime as dt, numpy as np, pandas as pd, pyarrow.parquet as pq, collections
ROOT = "/home/user/polymarket-lab"; EXT = ROOT + "/data/rewards_yield_map/ext"
c = json.load(open(ROOT + "/data/rewards_yield_map/candidates.json")); CIDS = sorted(c); ci_of = {k: i for i, k in enumerate(CIDS)}
g = json.load(open(ROOT + "/data/rewards_yield_map/gamma.json"))
L = {k: v for k, v in json.load(open(ROOT + "/studies/gaps/round1/r05_decided_rewarded/audit/a1_labels.json")).items() if v}
old = [k for k in L if k not in g]; dead = [k for k in L if k in g and L[k]["reason"] == "dead"]
cis = sorted(ci_of[k] for k in old + dead)
tags = sorted(set(f.split("/")[-1][:13] for f in glob.glob(EXT + "/2026-11-*.ev.s0.parquet")))
E, B = [], []
for t in tags:
    for j in range(3):
        E.append(pq.read_table(f"{EXT}/{t}.ev.s{j}.parquet", filters=[("ci", "in", cis), ("et", "=", 0)], columns=["ts", "rts", "ci", "isno", "price", "size", "buy", "ro"]).to_pandas())
        B.append(pq.read_table(f"{EXT}/{t}.bk.s{j}.parquet", filters=[("ci", "in", cis)]).to_pandas())
E = pd.concat(E, ignore_index=True); B = pd.concat(B, ignore_index=True)
O = pq.read_table(EXT + "/opening.parquet").to_pandas()
def snap(r):
    nb, na = {}, {}
    for px, sz in zip(r.bid_px, r.bid_sz):
        if sz > 0: (na if r.isno else nb)[(1000 - int(round(px * 1000))) if r.isno else int(round(px * 1000))] = sz
    for px, sz in zip(r.ask_px, r.ask_sz):
        if sz > 0: (nb if r.isno else na)[(1000 - int(round(px * 1000))) if r.isno else int(round(px * 1000))] = sz
    return nb, na
D0 = int(dt.datetime(2026, 11, 26, tzinfo=dt.timezone.utc).timestamp() * 1000)
for cid in old + dead:
    ci = ci_of[cid]; yw = L[cid]["label_yes"] == 1; T = L[cid]["T_ms"]
    e = E[E.ci == ci]; b = B[B.ci == ci]
    items = [(r.rts, 1, r.ro, "A" if ((not r.buy) != bool(r.isno)) else "B", (1000 - int(round(r.price * 1000))) if r.isno else int(round(r.price * 1000)), r.size) for r in e.itertuples()]
    items += [(r.rts, 0, r.ro, "S", r, None) for r in b.itertuples()]
    items.sort(key=lambda x: (x[0], x[1], x[2]))
    o = O[O.ci == ci]
    bids, asks = snap(o.sort_values("isno").iloc[0]) if len(o) else ({}, {})
    def lv():
        return {p: s for p, s in asks.items() if p <= 985} if yw else {1000 - p: s for p, s in bids.items() if p >= 15}
    hist = collections.OrderedDict(); seen_first = None; last_pre = None; levels_by_day = collections.defaultdict(set); zero_events = collections.Counter()
    prev = lv()
    first_after_T = None
    for it in items:
        t = it[0]
        if it[3] == "S": bids, asks = snap(it[4])
        else:
            dd = asks if it[3] == "A" else bids
            if it[5] > 0: dd[it[4]] = it[5]
            else: dd.pop(it[4], None)
        cur = lv()
        for p in prev:
            if p not in cur and t >= T: zero_events[p] += 1
        if t < T and cur: last_pre = t
        if t >= T and cur and first_after_T is None: first_after_T = t
        if t >= max(T, D0):
            day = dt.datetime.fromtimestamp(t / 1000, dt.timezone.utc).strftime("%m-%d")
            levels_by_day[day] |= set(cur)
        prev = cur
    if cid in old:
        st = lv()
        print("OLD", c[cid]["question"][-40:], "yes" if yw else "no", "rows", len(items), "levels<=985 by day", {d: sorted(v) for d, v in sorted(levels_by_day.items())},
              "disappear events", dict(zero_events), "end state", {p: round(s) for p, s in sorted(st.items())})
    else:
        print("DEAD", c[cid]["question"][-45:], "last pre-T depth", None if last_pre is None else round((T - last_pre) / 1000), "s before T; first post-T depth", first_after_T)
