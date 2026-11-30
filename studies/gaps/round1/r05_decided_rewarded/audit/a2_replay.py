# Auditor's own replay for RND1-05: instant winner-ask depth at <= 0.985 after the decided time, inside the rewarded window.
# Uses the auditor's labels (a1_labels.json); does not import executor code.
import json, glob, datetime as dt, numpy as np, pandas as pd, pyarrow.parquet as pq, sys, collections
ROOT = "/home/user/polymarket-lab"; EXT = ROOT + "/data/rewards_yield_map/ext"
c = json.load(open(ROOT + "/data/rewards_yield_map/candidates.json")); CIDS = sorted(c)
g = json.load(open(ROOT + "/data/rewards_yield_map/gamma.json")); P = json.load(open(ROOT + "/data/rewards_yield_map/params.json"))
L = {k: v for k, v in json.load(open(ROOT + "/studies/gaps/round1/r05_decided_rewarded/audit/a1_labels.json")).items() if v}
ci_of = {cid: i for i, cid in enumerate(CIDS)}
UTC = dt.timezone.utc
def ms(s): return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00").replace(" ", "T") if "T" not in s else s.replace("Z", "+00:00")).timestamp() * 1000)
win = {}
for cid, lab in L.items():
    ct = (g.get(cid) or {}).get("closedTime")
    ctm = None
    if ct:
        s = ct.replace(" ", "T"); s = s + ":00" if s.endswith("+00") else s
        ctm = int(dt.datetime.fromisoformat(s).timestamp() * 1000)
    ws = []
    for D in sorted(P.get(cid, {})):
        if not ("2026-11-26" <= D <= "2026-11-29"): continue
        a = int(dt.datetime.fromisoformat(D + "T00:00:00+00:00").timestamp() * 1000); b = a + 86400000
        if ctm is not None: b = min(b, ctm)
        a = max(a, lab["T_ms"])
        if a < b: ws.append((a, b, D))
    win[cid] = ws
md = [(cid, w[2]) for cid, ws in win.items() for w in ws]
print("labelled market-days with non-empty post-decision window:", len(md), "markets", sum(1 for w in win.values() if w))
print("of them with gamma record:", sum(1 for cid, d in md if cid in g))
cis = sorted(ci_of[cid] for cid, ws in win.items() if ws)
flt = [("ci", "in", cis)]
tags = sorted(set(f.split("/")[-1][:13] for f in glob.glob(EXT + "/2026-11-*.ev.s0.parquet")))
print("hours", len(tags), tags[0], tags[-1])
E, B = [], []
for t in tags:
    for j in range(3):
        E.append(pq.read_table(f"{EXT}/{t}.ev.s{j}.parquet", filters=flt, columns=["et", "ts", "rts", "ci", "isno", "price", "size", "buy", "best_bid", "best_ask", "ro"]).to_pandas())
        B.append(pq.read_table(f"{EXT}/{t}.bk.s{j}.parquet", filters=flt).to_pandas())
E = pd.concat(E, ignore_index=True); B = pd.concat(B, ignore_index=True)
O = pq.read_table(EXT + "/opening.parquet").to_pandas(); O = O[O.ci.isin(cis)]
print("rows ev", len(E), "bk", len(B))
res = []
for cid, ws in win.items():
    if not ws: continue
    ci = ci_of[cid]; yw = L[cid]["label_yes"] == 1
    e = E[E.ci == ci]; b = B[B.ci == ci]
    # top-of-book check from feed best_bid/best_ask fields (et 0 and 3), winner terms, in thousandths
    f = e[e.et.isin([0, 3])]
    bb = np.rint(f.best_bid.values * 1000); ba = np.rint(f.best_ask.values * 1000); no = f.isno.values
    yes_bid = np.where(no, 1000 - ba, bb); yes_ask = np.where(no, 1000 - bb, ba)
    w_ask = yes_ask if yw else 1000 - yes_bid
    # instant full replay in YES terms; events applied in receive-time order (auditor's choice)
    items = []
    for r in e[e.et == 0].itertuples():
        p = int(round(r.price * 1000)); side_yes_ask = (not r.buy) if not r.isno else r.buy
        lvl = 1000 - p if r.isno else p
        items.append((r.rts, 1, r.ro, "A" if side_yes_ask else "B", lvl, r.size))
    for r in b.itertuples():
        items.append((r.rts, 0, r.ro, "S", r, None))
    items.sort(key=lambda x: (x[0], x[1], x[2]))
    bids, asks = {}, {}
    o = O[O.ci == ci]
    def load_snap(r):
        nb, na = {}, {}
        for px, sz in zip(r.bid_px, r.bid_sz):
            if sz > 0:
                if r.isno: na[1000 - int(round(px * 1000))] = sz
                else: nb[int(round(px * 1000))] = sz
        for px, sz in zip(r.ask_px, r.ask_sz):
            if sz > 0:
                if r.isno: nb[1000 - int(round(px * 1000))] = sz
                else: na[int(round(px * 1000))] = sz
        return nb, na
    if len(o):
        oo = o.sort_values("isno").iloc[0]
        bids, asks = load_snap(oo)
    def take_depth():
        if yw: return sum(s for p, s in asks.items() if p <= 985), min([p for p in asks] or [9999])
        return sum(s for p, s in bids.items() if p >= 15), min([1000 - p for p in bids] or [9999])
    maxdepth = 0; minask = 9999; tdepth_ms = 0; last_t = None; lastd = 0
    W0 = min(w[0] for w in ws); W1 = max(w[1] for w in ws)
    def inwin(t): return any(a <= t < bb_ for a, bb_, _ in ws)
    d0, a0 = take_depth()
    nrows_win = 0
    for it in items:
        t = it[0]
        if it[3] == "S": bids, asks = load_snap(it[4]); 
        else:
            dd = asks if it[3] == "A" else bids
            if it[5] > 0: dd[it[4]] = it[5]
            else: dd.pop(it[4], None)
        if inwin(t):
            nrows_win += 1
            d, a = take_depth(); maxdepth = max(maxdepth, d); minask = min(minask, a)
    # state at window start (depth carried into the window without a new row)
    # recompute by replaying to W0
    sel = (f.rts.values >= W0) & (f.rts.values < W1)
    inw = np.array([inwin(t) for t in f.rts.values]) if len(f) else np.array([], bool)
    fmin = int(w_ask[inw].min()) if inw.any() else None
    res.append({"cid": cid, "q": c[cid]["question"], "scored": cid in g, "yes_winner": int(yw), "reason": L[cid]["reason"],
                "n_md": len(ws), "win_h": round(sum(b_ - a for a, b_, _ in ws) / 3.6e6, 2), "rows_in_win": nrows_win,
                "feed_rows_in_win": int(inw.sum()), "feed_min_winner_ask": fmin, "replay_max_takeable_shares_on_row": round(maxdepth, 2),
                "replay_min_winner_ask": minask})
df = pd.DataFrame(res)
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 200); pd.set_option("display.max_colwidth", 60)
print(df.drop(columns=["cid"]).to_string())
df.to_csv(ROOT + "/studies/gaps/round1/r05_decided_rewarded/audit/a2_replay.csv", index=False)
s = df[df.scored]
print("scored markets", len(s), "md", s.n_md.sum(), "with any feed winner ask<=985:", int((s.feed_min_winner_ask.fillna(9999) <= 985).sum()),
      "with replay takeable depth on a row:", int((s.replay_max_takeable_shares_on_row > 0).sum()))
