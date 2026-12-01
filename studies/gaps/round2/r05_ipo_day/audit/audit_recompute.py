"""RND2-05 audit: independent recomputation (does not import the executor's code).
Reads raw gamma (ev_closed.json), the perp trade list and candles, the tapes and the extracted archive rows.
usage: python3 -I audit_recompute.py"""
import json, os, pickle, glob, bisect, datetime as dt, collections

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
D = os.path.join(ROOT, "data", "r05_ipo_day")
OUTD = os.path.dirname(os.path.abspath(__file__))
U = lambda s: int(dt.datetime.strptime("2026-11-19 " + s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp())
H = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%H:%M:%S")
R = {}

# ---- ladders and winners straight from gamma ----
ev = json.load(open(os.path.join(D, "ev_closed.json")))
LAD = {}
for e in ev:
    if e["slug"] in ("anthropic-ipo-closing-market-cap-higher-strikes", "anthropic-opening-share-price-on-ipo-day"):
        k = "C" if "closing" in e["slug"] else "O"
        LAD[k] = {}
        for m in e["markets"]:
            toks = json.loads(m["clobTokenIds"]); op = json.loads(m["outcomePrices"])
            LAD[k][m["conditionId"]] = dict(title=m.get("groupItemTitle"), yes=toks[0], no=toks[1],
                                           val={toks[0]: float(op[0]), toks[1]: float(op[1])}, closed=m.get("closedTime"))
WIN = {k: [c for c, v in L.items() if v["val"][v["yes"]] == 1.0] for k, L in LAD.items()}
R["winners"] = {k: [LAD[k][c]["title"] for c in v] for k, v in WIN.items()}
R["closedTimes_O"] = sorted({v["closed"][:19] for v in LAD["O"].values()})
R["closedTime_min_C"] = min(v["closed"] for v in LAD["C"].values() if v["closed"] > "2026-11-19 21")
assert all(len(v) == 1 for v in WIN.values())
WC, WO = WIN["C"][0], WIN["O"][0]

# ---- signal (b): first perp trade in [110,120) on 19 Nov ----
pt = json.load(open(os.path.join(D, "perp_trades_0834_p1.json")))
inb = sorted((t["timestamp"], float(t["price"])) for t in pt if 110 <= float(t["price"]) < 120)
cand = json.load(open(os.path.join(D, "ant_candles_1m.json")))
day0 = U("00:00:00") * 1000
first_candle = min(c[0] for c in cand if c[0] >= day0 and float(c[2]) >= 110)
prior_hi = max(float(c[2]) for c in cand if c[0] < first_candle)
trade_minutes = {t["timestamp"] // 60000 * 60000 for t in pt}
R["signal_b"] = dict(first_in_bucket_trade=dt.datetime.fromtimestamp(inb[0][0] / 1000, dt.timezone.utc).isoformat(), price=inb[0][1],
                     first_candle_with_high_ge_110=H(first_candle // 1000), max_high_before=prior_hi,
                     trade_list_minutes=[H(m // 1000) for m in sorted(trade_minutes)], n_trades=len(pt),
                     first_strictly_above_110=dt.datetime.fromtimestamp(min(t for t, p in inb if p > 110) / 1000, dt.timezone.utc).isoformat())
sig_b = inb[0][0] / 1000.0
# next in-bucket candle after the 08:34 one
nxt = [c for c in cand if c[0] > first_candle and float(c[2]) >= 110 and float(c[3]) < 120]
R["signal_b"]["next_candle_touching_bucket"] = H(nxt[0][0] // 1000) if nxt else None

# ---- tapes ----
def tape(fn):
    return [json.loads(l) for l in open(os.path.join(D, fn))]
TC, TO = tape("tape_C.jsonl"), tape("tape_O.jsonl")
for name, T in (("C", TC), ("O", TO)):
    keys = [(r["ts"], r["tx"], r["token"], r["p"], r["z"], r["side"]) for r in T]
    R[f"tape_{name}"] = dict(rows=len(T), oldest=dt.datetime.fromtimestamp(min(r["ts"] for r in T), dt.timezone.utc).isoformat(),
                             newest=dt.datetime.fromtimestamp(max(r["ts"] for r in T), dt.timezone.utc).isoformat(),
                             dup_rows=len(keys) - len(set(keys)), sides=dict(collections.Counter(r["side"] for r in T)),
                             cids_outside_ladder=len({r["cid"] for r in T} - set(LAD[name])))

A0, A1 = U("21:00:30"), U("23:07:43")
B0 = int(sig_b + 30) + (0 if (sig_b + 30) % 1 == 0 else 1); B1 = U("18:52:44")
R["window_b_start"] = H(B0)
yesC, yesO = LAD["C"][WC]["yes"], LAD["O"][WO]["yes"]
usd = lambda r: r["p"] * r["z"]
Afills = [r for r in TC if r["side"] == "BUY" and r["token"] == yesC and r["p"] <= 0.97 and A0 <= r["ts"] <= A1]
Bfills = [r for r in TO if r["side"] == "BUY" and r["token"] == yesO and r["p"] <= 0.50 + 1e-12 and B0 <= r["ts"] <= B1]
A = sum(map(usd, Afills)); B = sum(map(usd, Bfills))
winC = [r for r in TC if r["side"] == "BUY" and r["token"] == yesC and A0 <= r["ts"] <= A1]
R["A"] = dict(usd=round(A, 2), fills=len(Afills), winner_yes_buys_in_window=len(winC), usd_all=round(sum(map(usd, winC)), 2),
              min_price=min(r["p"] for r in winC))
# also any SELL-of-No-of-winner (economic Yes purchase) at implied yes price <= cap
noC = LAD["C"][WC]["no"]; noO = LAD["O"][WO]["no"]
R["A"]["taker_sell_no_implied_yes_le_0.97_usd"] = round(sum((1 - r["p"]) * r["z"] for r in TC if r["side"] == "SELL" and r["token"] == noC and 1 - r["p"] <= 0.97 and A0 <= r["ts"] <= A1), 2)
R["B"] = dict(usd=round(B, 2), fills=len(Bfills), orders=len({r["tx"] for r in Bfills}),
              first=H(min(r["ts"] for r in Bfills)), last=H(max(r["ts"] for r in Bfills)),
              min_delay_after_signal_s=round(min(r["ts"] for r in Bfills) - sig_b, 1))
R["B"]["taker_sell_no_implied_yes_le_0.50_usd"] = round(sum((1 - r["p"]) * r["z"] for r in TO if r["side"] == "SELL" and r["token"] == noO and 1 - r["p"] <= 0.50 and B0 <= r["ts"] <= B1), 2)
R["D"] = round(A + B, 2)
byh = collections.defaultdict(float)
for r in Bfills: byh[H(r["ts"])[:2]] += usd(r)
R["B_by_hour"] = {k: round(v, 2) for k, v in sorted(byh.items())}
R["B_share_16h"] = round(byh.get("16", 0) / B, 4)
R["B_from_16:27"] = round(sum(usd(r) for r in Bfills if r["ts"] >= U("16:27:00")), 2)
# halves
mA = A0 + (A1 - A0) // 2; mB = B0 + (B1 - B0) // 2
R["halves"] = dict(cut_a=H(mA), cut_b=H(mB), first=round(sum(usd(r) for r in Afills if r["ts"] <= mA) + sum(usd(r) for r in Bfills if r["ts"] <= mB), 2),
                   second=round(sum(usd(r) for r in Afills if r["ts"] > mA) + sum(usd(r) for r in Bfills if r["ts"] > mB), 2))
# clusters by tx
cl = collections.defaultdict(float)
for r in Afills + Bfills: cl[r["tx"]] += usd(r)
s = sorted(cl.values(), reverse=True); tot = sum(s)
R["top_orders_share"] = {n: round(sum(s[:n]) / tot, 4) for n in (1, 3, 10)}
R["largest_order_usd"] = round(s[0], 2)

# ---- losing purchases at >= 0.97 ----
def losers(T, L, t0, t1):
    rows = [r for r in T if r["side"] == "BUY" and r["p"] >= 0.97 - 1e-12 and t0 <= r["ts"] <= t1]
    val = {}
    for c, v in L.items(): val.update(v["val"])
    lo = [r for r in rows if val[r["token"]] == 0.0]
    unk = [r for r in rows if r["token"] not in val]
    return dict(n=len(rows), usd=sum(map(usd, rows)), n_lose=len(lo), usd_lose=sum(map(usd, lo)), unknown=len(unk))
la = losers(TC, LAD["C"], A0, A1); lb = losers(TO, LAD["O"], B0, B1)
pool = lambda x, y, k: (x[k] + y[k])
R["loser"] = dict(a=la, b=lb, pooled_share_usd=round(pool(la, lb, "usd_lose") / pool(la, lb, "usd"), 5),
                  pooled_share_count=round(pool(la, lb, "n_lose") / pool(la, lb, "n"), 5),
                  b_share_usd=round(lb["usd_lose"] / lb["usd"], 5), b_share_count=round(lb["n_lose"] / lb["n"], 5))
# sensitivity: window (b) ending at the actual opening (~16:49); find first winner Yes trade >= 0.90 as the opening marker
op = min(r["ts"] for r in TO if r["token"] == yesO and r["p"] >= 0.90 and r["ts"] > U("16:00:00"))
R["opening_marker_first_winner_yes_ge_0.90"] = H(op)
for endname, end in (("16:48:59", U("16:48:59")), ("16:49:30", U("16:49:30")), ("16:50:00", U("16:50:00"))):
    lb2 = losers(TO, LAD["O"], B0, end)
    R[f"loser_b_end_{endname}"] = dict(b_share_usd=round(lb2["usd_lose"] / lb2["usd"], 5) if lb2["usd"] else None, b=lb2,
        pooled_share_usd=round((la["usd_lose"] + lb2["usd_lose"]) / (la["usd"] + lb2["usd"]), 5),
        pooled_share_count=round((la["n_lose"] + lb2["n_lose"]) / (la["n"] + lb2["n"]), 5),
        B=round(sum(usd(r) for r in Bfills if r["ts"] <= end), 2))
# what the pooled share would be if part (a) contained only purchases before the outcome was known: not computable as such; report
# the share with (a) restricted to the first 5 minutes of the window as an illustration
for mins in (5, 30):
    la2 = losers(TC, LAD["C"], A0, A0 + 60 * mins)
    R[f"pooled_if_a_window_first_{mins}min"] = round((la2["usd_lose"] + lb["usd_lose"]) / (la2["usd"] + lb["usd"]), 5)

# ---- archive: part (a) displayed Yes asks, part (b) support of B fills (own method: best_ask field of price_change and best_bid_ask rows) ----
hx = lambda tok: format(int(tok), "064x")
def best_ask_series(prefix, cid, tok):
    a = hx(tok); out = []; ltp = []; msgs = []
    for f in sorted(glob.glob(os.path.join(D, f"{prefix}_2026-11-19T*.pkl"))):
        P = pickle.load(open(f, "rb"))
        for r in P["rows"]:
            if r["market"] != cid: continue
            rt = (r["ts"] + (r["lag"] or 0)) / 1000.0
            if r["et"] in ("book", "price_change", "best_bid_ask"): msgs.append(rt)
            if r["a"] != a: continue
            if r["et"] in ("price_change", "best_bid_ask") and r["bk"] is not None:
                out.append((rt, r["ro"], float(r["bk"])))
            if r["et"] == "last_trade_price":
                ltp.append((r["ts"] / 1000.0, float(r["p"]), float(r["z"]), r["side"]))
        del P
    out.sort(); msgs.sort()
    return out, ltp, msgs
sC, ltpC, msgC = best_ask_series("ladderC", WC, yesC)
inA = [x for x in sC if A0 <= x[0] <= A1 + 1]
R["archive_a"] = dict(best_ask_points_in_window=len(inA), min_best_ask_in_window=min(x[2] for x in inA),
                      best_ask_at_window_start=[x[2] for x in sC if x[0] <= A0][-1])
R["archive_a"]["ltp_rows_window"] = sum(1 for t in ltpC if A0 <= t[0] <= A1)
R["archive_a"]["tape_rows_winner_market_window"] = sum(1 for r in TC if r["cid"] == WC and A0 <= r["ts"] <= A1)
sO, ltpO, msgO = best_ask_series("ladderO", WO, yesO)
tt = [x[0] for x in sO]
def min_ask(t0, t1):
    i = bisect.bisect_right(tt, t0) - 1
    vals = ([sO[i][2]] if i >= 0 else []) + [x[2] for x in sO[bisect.bisect_right(tt, t0):bisect.bisect_right(tt, t1)]]
    return min(vals) if vals else None
sup = []
for r in Bfills:
    m = min_ask(r["ts"] - 3, r["ts"] + 0.999)
    sup.append(m is not None and m <= r["p"] + 1e-9)
R["B_supported_own_method"] = dict(usd=round(sum(usd(r) for r, f in zip(Bfills, sup) if f), 2), fills=sum(sup))
def live(t):
    i = bisect.bisect_right(msgO, t) - 1
    return i >= 0 and t - msgO[i] <= 60
lv = [live(r["ts"] + 0.5) for r in Bfills]
R["B_live_own"] = dict(usd=round(sum(usd(r) for r, f in zip(Bfills, lv) if f), 2), fills=sum(lv))
# tape fill <-> archive last_trade_price match (same price and size within -10..+2 s of tape second)
ltp_by = collections.defaultdict(list)
for t, p, z, sd in ltpO: ltp_by[(round(p, 4), round(z, 2))].append(t)
matched = 0
for r in Bfills:
    ts = ltp_by.get((round(r["p"], 4), round(r["z"], 2)), [])
    if any(r["ts"] - 15 <= t <= r["ts"] + 2 for t in ts): matched += 1
R["B_fills_matched_in_archive_ltp"] = f"{matched}/{len(Bfills)}"
R["archive_b_ltp_rows_window"] = sum(1 for t in ltpO if B0 <= t[0] <= B1)
R["tape_b_rows_winner_market_window"] = sum(1 for r in TO if r["cid"] == WO and B0 <= r["ts"] <= B1)

json.dump(R, open(os.path.join(OUTD, "audit_numbers.json"), "w"), indent=1, default=str)
print(json.dumps(R, indent=1, default=str))
