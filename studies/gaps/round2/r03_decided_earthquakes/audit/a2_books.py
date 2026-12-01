"""Audit RND2-03, part 2: own replay of the winner-token book at each window's decision time from the extracted hour rows
(data/.../ex/<hour>.pkl, written by the executor's extractor; used as data). Own replay rules: receive clock ts+lag; latest
'book' snapshot of the stored asset received <= q, else the hour's opening_state; then price_change rows of that asset with
receive time in (snapshot time, q], applied in (receive time, row_ordinal) order; size 0 removes the level.
Winner book = stored book if winner is the stored asset, else mirror (asks = 1 - bids). Output a2_books.csv.
Run: python3 -I a2_books.py <data_dir>"""
import sys, os, json, pickle, csv
import numpy as np, pandas as pd
D = sys.argv[1]; HERE = os.path.dirname(os.path.abspath(__file__))
G = list(csv.DictReader(open(f"{D}/markets_extract.csv")))
row_of = {r["cid"]: i for i, r in enumerate(G)}
L = pd.read_csv(f"{D}/labels.csv")
L = L[L.late == 0].copy()
L["q"] = pd.to_datetime(L.decision, utc=True, format="ISO8601")
L["hour"] = L.q.dt.strftime("%Y-%m-%dT%H")
out = []
cache = {}
for hour, grp in L.groupby("hour"):
    p = f"{D}/ex/{hour}.pkl"
    if not os.path.exists(p):
        for r in grp.itertuples(): out.append(dict(cid=r.cid, hour=hour, book="missing"))
        continue
    X = pickle.load(open(p, "rb"))
    pcr = X["pc"]; books = X["book"]; op = X["open"]
    h0 = pd.Timestamp(hour + ":00", tz="UTC").value // 10**6
    for r in grp.itertuples():
        i = row_of[r.cid]; ay, an = 2 * i, 2 * i + 1
        q = int(r.q.value // 10**6)
        cnt = {a: int((pcr[2] == a).sum()) + sum(1 for b in books if b[3] == a) for a in (ay, an)}
        stored = ay if cnt[ay] >= cnt[an] else an
        if cnt[ay] == cnt[an] == 0 and stored not in op:
            stored = ay if ay in op else an
        snaps = [b for b in books if b[3] == stored and b[0] + b[1] <= q]
        if snaps:
            s = max(snaps, key=lambda b: (b[0] + b[1], b[2])); t0 = s[0] + s[1]; bids, asks = dict(s[4]), dict(s[5])
        elif stored in op:
            t0 = h0 - 1; bids, asks = dict(op[stored][0]), dict(op[stored][1])
        else:
            out.append(dict(cid=r.cid, hour=hour, book="no_state")); continue
        sel = (pcr[2] == stored)
        rt = pcr[0] + pcr[1]
        sel &= (rt > t0) & (rt <= q)
        idx = np.nonzero(sel)[0]
        idx = idx[np.lexsort((pcr[6][idx], rt[idx]))]
        for k in idx:
            pr, sz, buy = float(pcr[3][k]), float(pcr[4][k]), pcr[5][k] == 1.0
            side = bids if buy else asks
            if sz <= 0: side.pop(pr, None)
            else: side[pr] = sz
        win_tok = r.tok_yes if r.label == "Yes" else r.tok_no
        win_code = ay if r.label == "Yes" else an
        if win_code == stored:
            wb, wa = bids, asks
        else:
            wb = {round(1 - p_, 4): s_ for p_, s_ in asks.items()}; wa = {round(1 - p_, 4): s_ for p_, s_ in bids.items()}
        ba = min(wa) if wa else 1.0; bb = max(wb) if wb else 0.0
        dep = sum(p_ * s_ for p_, s_ in wa.items() if p_ <= 0.985 + 1e-9)
        dsh = sum(s_ for p_, s_ in wa.items() if p_ <= 0.985 + 1e-9)
        ah = wb.get(0.97, 0.0)
        out.append(dict(cid=r.cid, hour=hour, book="ok", stored_is_winner=int(win_code == stored), other_rows=min(cnt.values()),
                        best_ask=ba, best_bid=bb, depth_usd=dep, depth_sh=dsh, ahead097=ah,
                        asks_le985=json.dumps(sorted((p_, s_) for p_, s_ in wa.items() if p_ <= 0.985 + 1e-9))))
O = pd.DataFrame(out)
O.to_csv(f"{HERE}/a2_books.csv", index=False)
print(O.book.value_counts().to_dict())
W = pd.read_csv(f"{D}/windows.csv")
M = O.merge(W[["cid", "book", "best_ask", "best_bid", "depth_usd", "mk_bid_ahead"]], on="cid", suffixes=("", "_ex"))
ok = M[M.book == "ok"]
print("executor book ok:", (W.book == "ok").sum(), " mine ok:", (O.book == "ok").sum(), " both ok:", ((M.book == "ok") & (M.book_ex == "ok")).sum())
for a, b in (("best_ask", "best_ask_ex"), ("best_bid", "best_bid_ex"), ("depth_usd", "depth_usd_ex"), ("ahead097", "mk_bid_ahead")):
    d = (ok[a] - ok[b]).abs()
    print(a, "mismatches >1e-6:", int((d > 1e-6).sum()), "max diff", round(d.max(), 4))
print("windows with depth<=0.985:", int((ok.depth_usd > 0).sum()), "median", ok.depth_usd.median(), "sum", round(ok.depth_usd.sum(), 2))
print(ok[ok.depth_usd > 0][["cid", "hour", "best_ask", "depth_usd", "asks_le985"]].to_string())
print("other-token rows (max):", ok.other_rows.max())
mm = ok[(ok.best_ask - ok.best_ask_ex).abs() > 1e-6]
print(mm[["cid", "hour", "best_ask", "best_ask_ex", "best_bid", "best_bid_ex", "depth_usd", "depth_usd_ex"]].head(20).to_string())
