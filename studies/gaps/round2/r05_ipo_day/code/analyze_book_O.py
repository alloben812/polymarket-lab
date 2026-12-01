"""Archive cross-check of part (b): displayed Yes asks of the winning bucket of Ladder O, support and liveness of the tape fills. python3 -I analyze_book_O.py"""
import pickle, json, csv, datetime as dt, bisect, sys
sys.path.insert(0, __import__("os").path.dirname(__file__))
from analyze_tape import load, winbuys, WIN_O, START_B, END_B, D, OUT
L = json.load(open(f"{D}/ladders.json"))
YES = hex(int(L[WIN_O]["yes"]))[2:].zfill(64)
CAP = 0.50
hms = lambda ms: dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime("%H:%M:%S")
timeline = []   # (recv_ms, best_yes_ask or None, stock_usd_le_cap)
msg_times = []
res = {}
for hh in ["08", "09", "10", "11", "12", "13", "14", "15", "16", "17", "18"]:
    P = pickle.load(open(f"{D}/ladderO_2026-11-19T{hh}.pkl", "rb")); h0 = P["h0"]
    o = P["open"][YES]; bids, asks = dict(o["bids"]), dict(o["asks"])
    msgs = []
    for r in P["rows"]:
        if r["market"] != WIN_O: continue
        rt = r["ts"] + (r["lag"] or 0)
        if r["et"] in ("book", "price_change", "best_bid_ask"): msg_times.append(rt)
        if r["a"] != YES: continue
        if r["et"] == "book": msgs.append((r["ro"], rt, "S", (r["bids"], r["asks"])))
        elif r["et"] == "price_change": msgs.append((r["ro"], rt, "C", (round(float(r["p"]), 4), float(r["z"]), r["side"] == "BUY")))
    msgs.sort(key=lambda x: x[0])
    st = lambda a: (min(a) if a else None, sum(p * s for p, s in a.items() if p <= CAP))
    timeline.append((h0,) + st(asks)); tcur = h0
    for ro, rt, k, v in msgs:
        tcur = max(tcur, rt)
        if k == "S": bids, asks = dict(v[0]), dict(v[1])
        else:
            p, z, isb = v; d = bids if isb else asks
            if z > 0: d[p] = z
            else: d.pop(p, None)
        timeline.append((tcur,) + st(asks))
timeline.sort(key=lambda e: e[0]); msg_times.sort()
tt = [e[0] for e in timeline]
T0 = START_B * 1000; T1 = END_B * 1000 + 999
def best_ask_min(a, b):
    i = bisect.bisect_right(tt, a) - 1
    vals = [timeline[i][1]] if i >= 0 else []
    j = bisect.bisect_right(tt, b)
    vals += [e[1] for e in timeline[max(i + 1, 0):j]]
    vals = [v for v in vals if v is not None]
    return min(vals) if vals else None
def live(q):
    i = bisect.bisect_right(msg_times, q) - 1
    return i >= 0 and q - msg_times[i] <= 60000
O = load("tape_O.jsonl")
B = winbuys(O, WIN_O, START_B, END_B, CAP)
sup = []; lv = []
for r in B:
    a = best_ask_min(r["ts"] * 1000 - 3000, r["ts"] * 1000 + 999)
    sup.append(a is not None and a <= r["p"] + 1e-9); lv.append(live(r["ts"] * 1000 + 500))
usd = lambda rows, flags: sum(r["usd"] for r, f in zip(rows, flags) if f)
res["B_usd"] = sum(r["usd"] for r in B); res["B_fills"] = len(B)
res["B_usd_book_supported"] = usd(B, sup); res["B_fills_supported"] = sum(sup)
res["B_usd_live"] = usd(B, lv); res["B_fills_live"] = sum(lv)
res["B_usd_supported_and_live"] = usd(B, [a and b for a, b in zip(sup, lv)])
# displayed stock <= 0.50 at the window start and over time
i = bisect.bisect_right(tt, T0) - 1
res["stock_le_0.50_at_window_start"] = dict(recv=hms(timeline[i][0]), best_ask=timeline[i][1], usd=timeline[i][2])
inside = [e for e in timeline if T0 <= e[0] <= T1]
res["max_stock_usd_le_0.50"] = max([e[2] for e in inside] + [timeline[i][2]])
# per-hour: displayed stock max and fills by hour
rows = []
for hh in ["08", "09", "10", "11", "12", "13", "14", "15", "16", "17", "18"]:
    a = int(dt.datetime(2026, 11, 19, int(hh), tzinfo=dt.timezone.utc).timestamp() * 1000); b = a + 3600000 - 1
    ins = [e for e in timeline if max(a, T0) <= e[0] <= min(b, T1)]
    fills = [(r, s, l) for r, s, l in zip(B, sup, lv) if a <= r["ts"] * 1000 <= b]
    rows.append([hh, len(fills), round(sum(r["usd"] for r, s, l in fills), 2), round(sum(r["usd"] for r, s, l in fills if s), 2), round(sum(r["usd"] for r, s, l in fills if l), 2),
                 round(max([e[2] for e in ins] or [0]), 2), min([e[1] for e in ins if e[1] is not None] or [None]) if any(e[1] is not None for e in ins) else None])
with open(f"{OUT}/t_part_b_by_hour.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["hour_utc", "fills_le_0.50", "usd_le_0.50", "usd_book_supported", "usd_live", "max_displayed_yes_ask_stock_le_0.50_usd", "lowest_best_yes_ask_seen"]); w.writerows(rows)
# resolved row time
for hh in ("18",):
    P = pickle.load(open(f"{D}/ladderO_2026-11-19T{hh}.pkl", "rb"))
    rs = [r for r in P["rows"] if r["et"] == "market_resolved" and r["market"] == WIN_O]
    res["market_resolved_recv_time_winner"] = [hms(r["ts"] + (r["lag"] or 0)) for r in rs]
# liveness: longest gap between messages in the window
gaps = [(b - a) / 1000 for a, b in zip(msg_times[:-1], msg_times[1:]) if b >= T0 and a <= T1]
res["max_message_gap_s_in_window"] = max(gaps) if gaps else None
res["messages_in_window"] = sum(1 for t in msg_times if T0 <= t <= T1)
json.dump(res, open(f"{OUT}/book_numbers_O.json", "w"), indent=1); print(json.dumps(res, indent=1))
print(open(f"{OUT}/t_part_b_by_hour.csv").read())
