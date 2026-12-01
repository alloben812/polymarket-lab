"""Audit RND2-03, part 1: settlement / D2 from gamma, window count, request pacing, tape-only upper bound of the maker leg.
Own code; reads executor's intermediate files as data only. Run: python3 -I a1_labels_tapes.py <data_dir>"""
import sys, json, csv, os, collections
import pandas as pd, numpy as np
D = sys.argv[1]
G = json.load(open(f"{D}/gamma/events_all.json"))
gm = {}
for e in G:
    for m in e.get("markets", []):
        gm[m["conditionId"]] = (e["slug"], m)
L = pd.read_csv(f"{D}/labels.csv")
print("labels rows", len(L), "classes", L.cls.value_counts().to_dict())
bad = 0; d2 = 0; nwin = 0; cls_w = collections.Counter(); late_mis = 0; fee_mis = 0
win_rows = []
for r in L.itertuples():
    ev, m = gm[r.cid]
    op = json.loads(m["outcomePrices"]); oc = json.loads(m["outcomes"])
    if sorted(op) != ["0", "1"] or not m.get("closed"):
        bad += 1; continue
    winner = oc[op.index("1")]
    if winner != r.label: d2 += 1; print("D2 disagreement", r.cid, r.label, winner)
    ct = pd.Timestamp(m["closedTime"].replace(" ", "T").replace("+00", "+00:00"))
    dec = pd.Timestamp(r.decision)
    st = pd.Timestamp(m["startDate"])
    if dec < st: print("decision before start", r.cid)
    late = int(ct <= dec)
    if late != r.late: late_mis += 1
    fr = (m.get("feeSchedule") or {}).get("rate", 0) if m.get("feesEnabled") else 0
    if abs(float(fr) - float(r.fee_rate)) > 1e-9: fee_mis += 1
    if not late:
        nwin += 1; cls_w[r.cls] += 1
        toks = json.loads(m["clobTokenIds"])
        win_rows.append(dict(cid=r.cid, event=ev, cls=r.cls, label=r.label, dec=dec, closed=ct, wtok=toks[oc.index(r.label)], ltok=toks[1 - oc.index(r.label)]))
print("not settled 0/1:", bad, "D2:", d2, "windows:", nwin, dict(cls_w), "late mismatches:", late_mis, "fee mismatches:", fee_mis)
W = pd.DataFrame(win_rows)
# fees enabled check info
# tape-only bound: all taker sells of winner exposure at pw <= 0.97 after decision, before close
tot_r09 = 0; per = []
for w in W.itertuples():
    p = f"{D}/tapes/{w.cid}.json"
    t = json.load(open(p))
    v = 0.0; vall = 0.0
    q = w.dec.timestamp(); c = w.closed.timestamp()
    for x in t["rows"]:
        if not (x["ts"] > q and x["ts"] <= c): continue
        win = x["token"] == w.wtok
        if not win and x["token"] != w.ltok: print("token mismatch", w.cid); continue
        pw = x["price"] if win else 1 - x["price"]
        sell = (win and x["side"] == "SELL") or ((not win) and x["side"] == "BUY")
        if sell and pw <= 0.97 + 1e-9:
            v += x["size"]
    per.append(dict(cid=w.cid, event=w.event, cls=w.cls, elig=v, complete=t.get("complete"), late_trades=sum(1 for x in t["rows"] if x["ts"] > c)))
P = pd.DataFrame(per)
P.to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "a1_tape_elig.csv"), index=False)
print("tapes incomplete:", (P.complete != True).sum(), "trades after close:", P.late_trades.sum())
print("windows with eligible winner-sell volume at <=0.97:", (P.elig > 0).sum(), "total shares", round(P.elig.sum(), 2))
# upper bound: every eligible share fills our bid at 0.97, gain 0.03/share, no capital limit, no queue, no size cap
print("maker UB no cap/no size cap/no queue USD:", round(0.03 * P.elig.sum(), 2), "-> per month", round(0.03 * P.elig.sum() / (105 / 30.44), 2))
# with 200 USD bid size cap per window (206.19 shares)
ub200 = 0.03 * np.minimum(P.elig, 200 / 0.97).sum()
print("maker UB, 200 USD bid per window, no capital overlap:", round(ub200, 2), "per month", round(ub200 / 3.449, 2))
print(P.sort_values("elig", ascending=False).head(10).to_string())
# request pacing
R = [l.rstrip("\n").split("\t") for l in open(f"{D}/requests.log")]
byh = collections.defaultdict(list)
for x in R: byh[x[1]].append(pd.Timestamp(x[0]).timestamp())
for h, ts in byh.items():
    ts = sorted(ts); g = np.diff(ts)
    print(h, len(ts), "min gap s", g.min() if len(g) else None, "gaps <2s:", int((g < 2).sum()), "codes", collections.Counter(x[3] for x in R if x[1] == h))
hf = [x for x in R if x[1] == "huggingface.co"]
import re
files = collections.Counter(re.sub(r"\?.*", "", x[2]).split("/")[-1] for x in hf)
print("hf distinct paths", len(files), "repeats", sum(1 for v in files.values() if v > 1))
hrs = set(re.findall(r"(2026-\d\d-\d\dT\d\d)", " ".join(x[2] for x in hf)))
print("hf distinct hour tags", len(hrs))
