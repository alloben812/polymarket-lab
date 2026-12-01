"""Audit RND2-03, part 3: own taker and maker legs per window (no capital rule), compared with the executor's windows_nocap.csv,
then an own account simulation with the 200 USD rule as written in NOTES_IMPL, compared with windows.csv; plus tape bounds for
taker liquidity over the whole window. Run: python3 -I a3_legs.py <data_dir>"""
import sys, os, json
import numpy as np, pandas as pd
D = sys.argv[1]; HERE = os.path.dirname(os.path.abspath(__file__))
G = {}
for e in json.load(open(f"{D}/gamma/events_all.json")):
    for m in e["markets"]: G[m["conditionId"]] = (e["slug"], m)
L = pd.read_csv(f"{D}/labels.csv"); L = L[L.late == 0].copy()
B = pd.read_csv(f"{HERE}/a2_books.csv")
L = L.merge(B[["cid", "book", "best_ask", "asks_le985", "ahead097"]], on="cid", how="left")
L["q"] = pd.to_datetime(L.decision, utc=True, format="ISO8601"); L["c"] = pd.to_datetime(L.closed_time, utc=True, format="ISO8601")
rows = []
for r in L.itertuples():
    ev, m = G[r.cid]; oc = json.loads(m["outcomes"]); toks = json.loads(m["clobTokenIds"])
    wt = toks[oc.index(r.label)]; rate = float(r.fee_rate)
    t = json.load(open(f"{D}/tapes/{r.cid}.json"))["rows"]
    q = r.q.timestamp(); c = r.c.timestamp()
    ws, wb_vol, wb_gain = [], 0.0, 0.0
    for x in sorted(t, key=lambda x: x["ts"]):
        if not (q < x["ts"] <= c): continue
        win = x["token"] == wt
        pw = x["price"] if win else round(1 - x["price"], 6)
        sell = (x["side"] == "SELL") == win
        if sell and pw <= 0.97 + 1e-9: ws.append(x["size"])
        if (not sell) and pw <= 0.985 + 1e-9:
            wb_vol += x["size"]; wb_gain += x["size"] * (1 - pw - rate * pw * (1 - pw))
    have = r.book == "ok" or (isinstance(r.book, str) and r.book == "no_state")
    d = dict(cid=r.cid, event=ev, cls=r.cls, q=r.q, c=r.c, have=int(have), elig=sum(ws), tape_winbuy985_sh=wb_vol, tape_winbuy985_gain=wb_gain)
    if have:
        asks = json.loads(r.asks_le985) if r.book == "ok" else []
        ba = r.best_ask if r.book == "ok" else 1.0
        ahead = r.ahead097 if r.book == "ok" else 0.0
        d.update(asks=asks, ba=ba, ahead=ahead, rate=rate)
    rows.append(d)
R = pd.DataFrame(rows)

def legs(d, cap_taker=50.0, maker_usd=50.0):
    """taker sweep up to cap_taker USD; maker bid maker_usd/0.97 shares if best ask > 0.97"""
    sh = cost = net = 0.0
    for p, s in sorted(d["asks"]):
        if cost >= cap_taker - 1e-12: break
        take = min(s, (cap_taker - cost) / p)
        sh += take; cost += take * p; net += take * (1 - p - d["rate"] * p * (1 - p))
    msz = 0.0; mfill = 0.0; mfill_r09 = 0.0
    if d["ba"] > 0.97 + 1e-12 and maker_usd >= 5:
        msz = maker_usd / 0.97
        mfill = max(0.0, min(msz, d["elig"] - d["ahead"])); mfill_r09 = min(msz, d["elig"])
    return sh, cost, net, msz, mfill, mfill_r09

H = R[R.have == 1].copy()
out = [legs(d) for d in H.to_dict("records")]
H[["tk_sh", "tk_cost", "tk_net", "mk_sz", "mk_fill", "mk_fill_r09"]] = out
H["mk_net"] = 0.03 * H.mk_fill; H["mk_net_r09"] = 0.03 * H.mk_fill_r09
WN = pd.read_csv(f"{D}/windows_nocap.csv")
M = H.merge(WN[["cid", "tk_shares", "tk_net", "mk_fill", "mk_net"]].rename(columns=lambda k: k if k == "cid" else k + "_ex"), on="cid")
for a in ("tk_shares", "tk_net", "mk_fill", "mk_net"):
    mine = {"tk_shares": "tk_sh"}.get(a, a)
    dd = (M[mine].fillna(0) - M[a + "_ex"].fillna(0)).abs()
    print("nocap", a, "mismatch>1e-3:", int((dd > 1e-3).sum()), "mine sum", round(M[mine].sum(), 4), "exec sum", round(M[a + "_ex"].fillna(0).sum(), 4))
print("nocap total net mine:", round(H.tk_net.sum() + H.mk_net.sum(), 4), " per month", round((H.tk_net.sum() + H.mk_net.sum()) / (105 / 30.44), 3))

# own account simulation (NOTES_IMPL): events in decision order; free capital 200; taker cost taken first (cut to fit), maker reserve 50 if free >= 5
# (reserve = min(50, free)? NOTES says skipped under 5; we use min(50, free) for the bid size); capital returns at close.
def account(H, cap=200.0, exact_reserve=True):
    H = H.sort_values(["q", "cid"]).reset_index(drop=True)
    locks = []  # (release_time, amount)
    res = []
    for d in H.to_dict("records"):
        locks = [(t_, a_) for t_, a_ in locks if t_ > d["q"]]
        free = cap - sum(a_ for _, a_ in locks)
        sh, cost, net, msz, mf, mf9 = legs(d, cap_taker=min(50.0, free))
        free -= cost
        if cost > 0: locks.append((d["c"], cost))
        mk = 0.0; placed = 0
        if d["ba"] > 0.97 + 1e-12 and free >= 5:
            usd = min(50.0, free); placed = 1
            _, _, _, msz, mf, mf9 = legs(d, cap_taker=0.0, maker_usd=usd)
            mk = 0.03 * mf; locks.append((d["c"], usd))
        else:
            mf = mf9 = 0.0
        res.append(dict(cid=d["cid"], event=d["event"], cls=d["cls"], q=d["q"], tk_sh=sh, tk_cost=cost, tk_net=net, mk_placed=placed, mk_fill=mf, mk_net=mk, mk_fill_r09=mf9))
    return pd.DataFrame(res)
A = account(H)
A.to_csv(f"{HERE}/a3_account.csv", index=False)
W = pd.read_csv(f"{D}/windows.csv")
M2 = A.merge(W[["cid", "tk_shares", "tk_net", "mk_fill", "mk_net"]].rename(columns=lambda k: k if k == "cid" else k + "_ex"), on="cid")
for a, b in (("tk_sh", "tk_shares_ex"), ("tk_net", "tk_net_ex"), ("mk_fill", "mk_fill_ex"), ("mk_net", "mk_net_ex")):
    dd = (M2[a].fillna(0) - M2[b].fillna(0)).abs()
    print("cap", a, "mismatch>1e-3:", int((dd > 1e-3).sum()), "mine", round(M2[a].sum(), 4), "exec", round(M2[b].fillna(0).sum(), 4))
net = A.tk_net.sum() + A.mk_net.sum(); mo = 105 / 30.44
print(f"account: taker fills {int((A.tk_sh>0).sum())} shares {A.tk_sh.sum():.2f} cost {A.tk_cost.sum():.2f} net {A.tk_net.sum():.4f}; maker placed {A.mk_placed.sum()} filled {int((A.mk_fill>0).sum())} shares {A.mk_fill.sum():.2f} net {A.mk_net.sum():.4f}; r09 shares {A.mk_fill_r09.sum():.2f}")
print(f"D1 net {net:.4f} per month {net/mo:.3f}; scaled x203/{len(A)} {net/mo*203/len(A):.3f}; scaled x203/166 {net/mo*203/166:.3f}")
A = A.sort_values("q").reset_index(drop=True); n1 = (len(A) + 1) // 2
print("halves", round((A.tk_net + A.mk_net)[:n1].sum(), 4), round((A.tk_net + A.mk_net)[n1:].sum(), 4), n1, len(A) - n1)
ev = (A.assign(n=A.tk_net + A.mk_net).groupby("event").n.sum().sort_values(ascending=False))
print("top1/3/10 share", [round(ev.head(k).sum() / net, 3) for k in (1, 3, 10)], "events with net>0", int((ev > 0).sum()), ev.head(6).round(4).to_dict())
T = A[A.cls.isin(["Tw", "Tc"])]; tn = T.tk_net.sum() + T.mk_net.sum()
print(f"T alone: windows with book {len(T)}, net {tn:.4f}, per month {tn/mo:.3f}, scaled x12/{len(T)} {tn/mo*12/len(T):.3f}")
# whole-window tape bound on taker liquidity at <= 0.985 (all buys of winner exposure after q, any taker)
print("tape: winner-exposure buys at <=0.985 after decision, all 203 windows: shares", round(R.tape_winbuy985_sh.sum(), 2), "gain after fee", round(R.tape_winbuy985_gain.sum(), 2), "windows", int((R.tape_winbuy985_sh > 0).sum()))
ub = R.tape_winbuy985_gain.sum() + 0.03 * R.elig.sum()
print("crude upper bound all trades at <=0.985 taken by us + all winner sells <=0.97 into our bid, 203 windows:", round(ub, 2), "per month", round(ub / mo, 2))
print(R.sort_values("tape_winbuy985_gain", ascending=False)[["event", "cls", "tape_winbuy985_sh", "tape_winbuy985_gain"]].head(8).to_string())
