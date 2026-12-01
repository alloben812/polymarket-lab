"""Tape-based numbers of RND2-05 (definitions: NOTES_IMPL.frozen.md section 4). python3 -I analyze_tape.py"""
import json, csv, collections, datetime as dt, os, sys
import os
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
D = f"{ROOT}/data/r05_ipo_day"
OUT = f"{ROOT}/studies/gaps/round2/r05_ipo_day/out"
U = lambda y, mo, d, h, mi, s: int(dt.datetime(y, mo, d, h, mi, s, tzinfo=dt.timezone.utc).timestamp())
hms = lambda t: dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%H:%M:%S")
L = json.load(open(f"{D}/ladders.json"))
WIN_C = "0x67644dafb1cb9f5dda7cc1b5666e93c1ca539da38cafb17b4ebca6493a04e25b"
WIN_O = "0x7a1fcc4001764956c775022cc99a2a3a3013f30052df4f281f1a7eee785b79c8"
SIG_A = U(2026, 11, 19, 21, 0, 0); START_A = SIG_A + 30; END_A = U(2026, 11, 19, 23, 7, 43)
SIG_B_MS = 1795077290320  # 08:34:50.320 UTC
START_B = 1795077290 + 31 - 0  # first whole second admitted: 08:35:21
assert hms(START_B) == "08:35:21"
END_B = U(2026, 11, 19, 18, 52, 44)
WINNER_OWN_CLOSE = U(2026, 11, 20, 0, 44, 13)
RATE = 0.05

def load(f):
    R = [json.loads(l) for l in open(f"{D}/{f}")]
    for r in R:
        info = L[r["cid"]]
        r["yes_win"] = info["yes_win"]
        r["val"] = (1.0 if info["yes_win"] else 0.0) if r["oi"] == 0 else (0.0 if info["yes_win"] else 1.0)
        r["usd"] = r["p"] * r["z"]
        r["title"] = info["title"]
    return R

def fee(r): return RATE * r["p"] * (1 - r["p"]) * r["z"]

def winbuys(R, cid, lo, hi, pmax):
    return [r for r in R if r["cid"] == cid and r["oi"] == 0 and r["side"] == "BUY" and lo <= r["ts"] <= hi and r["p"] <= pmax + 1e-12]

def summ(rows):
    usd = sum(r["usd"] for r in rows); sh = sum(r["z"] for r in rows)
    prof = sum(r["z"] * (1 - r["p"]) for r in rows); fe = sum(fee(r) for r in rows)
    return dict(n=len(rows), orders=len({r["tx"] for r in rows}), usd=usd, shares=sh, gross_profit=prof, fees=fe, net_profit=prof - fe)

def losers(R, lo, hi):
    pool = [r for r in R if r["side"] == "BUY" and lo <= r["ts"] <= hi and r["p"] >= 0.97 - 1e-12]
    lose = [r for r in pool if r["val"] == 0.0]
    return dict(n_all=len(pool), n_lose=len(lose), usd_all=sum(r["usd"] for r in pool), usd_lose=sum(r["usd"] for r in lose))

if __name__ == "__main__":
    C = load("tape_C.jsonl"); O = load("tape_O.jsonl")
    res = {}
    A = winbuys(C, WIN_C, START_A, END_A, 0.97); B = winbuys(O, WIN_O, START_B, END_B, 0.50)
    res["A"] = summ(A); res["B"] = summ(B)
    res["D_usd"] = res["A"]["usd"] + res["B"]["usd"]
    la = losers(C, START_A, END_A); lb = losers(O, START_B, END_B)
    res["loser_a"] = la; res["loser_b"] = lb
    pool = {k: la[k] + lb[k] for k in la}; res["loser_pooled"] = pool
    res["loser_share_usd"] = (pool["usd_lose"] / pool["usd_all"]) if pool["usd_all"] > 0 else 0.0
    res["loser_share_count"] = (pool["n_lose"] / pool["n_all"]) if pool["n_all"] > 0 else 0.0
    # halves
    mid_a = START_A + (END_A - START_A) // 2; mid_b = START_B + (END_B - START_B) // 2
    res["mid_a"], res["mid_b"] = hms(mid_a), hms(mid_b)
    h = {}
    for nm, rows_a, rows_b in (("first", [r for r in A if r["ts"] <= mid_a], [r for r in B if r["ts"] <= mid_b]),
                               ("second", [r for r in A if r["ts"] > mid_a], [r for r in B if r["ts"] > mid_b])):
        h[nm] = dict(A=sum(r["usd"] for r in rows_a), B=sum(r["usd"] for r in rows_b))
        h[nm]["D"] = h[nm]["A"] + h[nm]["B"]
    la1, lb1 = losers(C, START_A, mid_a), losers(O, START_B, mid_b); la2, lb2 = losers(C, mid_a + 1, END_A), losers(O, mid_b + 1, END_B)
    for nm, x, y in (("first", la1, lb1), ("second", la2, lb2)):
        ua, ul = x["usd_all"] + y["usd_all"], x["usd_lose"] + y["usd_lose"]
        h[nm]["loser_share_usd"] = ul / ua if ua > 0 else 0.0; h[nm]["loser_den_usd"] = ua
    res["halves"] = h
    # clusters (transaction hash)
    def clus(rows):
        by = collections.defaultdict(float)
        for r in rows: by[r["tx"]] += r["usd"]
        v = sorted(by.values(), reverse=True); tot = sum(v)
        return dict(total=tot, orders=len(v), **{f"top{k}": (sum(v[:k]) / tot if tot else 0.0) for k in (1, 3, 10)})
    res["clusters"] = dict(A=clus(A), B=clus(B), D=clus(A + B))
    # sensitivity declared in NOTES: winner's own closedTime as window end; liveness is in the book script
    A2 = winbuys(C, WIN_C, START_A, WINNER_OWN_CLOSE, 0.97)
    res["A_to_winner_closedtime"] = summ(A2)
    # time since signal (descriptive table; the first 30 s are outside the rule)
    edges = [(0, 1), (1, 5), (5, 30), (30, 60), (60, 300), (300, 1800), (1800, 10**9)]
    rows_t = []
    for part, cid, R, sig, end, pmax in (("A", WIN_C, C, SIG_A, END_A, 0.97), ("B", WIN_O, O, 1795077290, END_B, 0.50)):
        wb = [r for r in R if r["cid"] == cid and r["oi"] == 0 and r["side"] == "BUY" and r["ts"] >= sig and r["ts"] <= end and r["p"] <= pmax + 1e-12]
        tot = sum(r["usd"] for r in wb)
        for lo, hi in edges:
            sub = [r for r in wb if lo <= r["ts"] - sig < hi]
            rows_t.append([part, f"{lo}-{hi if hi < 10**9 else 'inf'}", len(sub), round(sum(r["usd"] for r in sub), 2), round(sum(r["usd"] for r in sub) / tot, 4) if tot else 0])
    with open(f"{OUT}/t_since_signal.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["part", "seconds_since_signal", "fills", "usd", "share_of_part_usd_from_signal"]); w.writerows(rows_t)
    # by price band, per part
    bands = [(0, .5), (.5, .8), (.8, .9), (.9, .95), (.95, .97), (.97, .99), (.99, 1.001)]
    rows_p = []
    for part, cid, R, lo, hi in (("A", WIN_C, C, START_A, END_A), ("B", WIN_O, O, START_B, END_B)):
        wb = [r for r in R if r["cid"] == cid and r["oi"] == 0 and r["side"] == "BUY" and lo <= r["ts"] <= hi]
        for a, b in bands:
            sub = [r for r in wb if a <= r["p"] < b]
            rows_p.append([part, f"[{a},{b})", len(sub), round(sum(r["usd"] for r in sub), 2), round(sum(r["z"] for r in sub), 2)])
    with open(f"{OUT}/t_price_bands_winner_buys.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["part", "price_band", "fills", "usd", "shares"]); w.writerows(rows_p)
    # by market in window (all BUY rows), both tokens
    rows_m = []
    for part, R, lo, hi in (("A", C, START_A, END_A), ("B", O, START_B, END_B)):
        by = collections.defaultdict(lambda: [0, 0.0, 0, 0.0, 0, 0.0])
        for r in R:
            if r["side"] == "BUY" and lo <= r["ts"] <= hi:
                k = (r["title"], r["oi"], "win" if r["val"] == 1 else "lose"); b = by[k]
                b[0] += 1; b[1] += r["usd"]
                if r["p"] >= 0.97: b[2] += 1; b[3] += r["usd"]
        for k, b in sorted(by.items()):
            rows_m.append([part, k[0], "Yes" if k[1] == 0 else "No", k[2], b[0], round(b[1], 2), b[2], round(b[3], 2)])
    with open(f"{OUT}/t_buys_by_market.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["part", "bucket", "token", "token_result", "buy_fills", "buy_usd", "buy_fills_ge_0.97", "buy_usd_ge_0.97"]); w.writerows(rows_m)
    # per-minute table of winner purchases <= cap (part A) for the figure of availability
    json.dump(res, open(f"{OUT}/tape_numbers.json", "w"), indent=1)
    print(json.dumps(res, indent=1))
