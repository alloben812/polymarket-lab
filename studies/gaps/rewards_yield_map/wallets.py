#!/usr/bin/env python3
"""Daily reward income / trade result / fees / rebates / net for the wallets in data/r3/reward_wallets.json.
Run: python3 -I studies/gaps/rewards_yield_map/wallets.py fetch <stop_epoch>   (stop_epoch from `date -u +%s`)
     python3 -I studies/gaps/rewards_yield_map/wallets.py report
Day D (UTC) = cumulative at 00:00 of D+1 minus cumulative at 00:00 of D. The last point is a partial day (flagged)."""
import sys, os, json, time, csv, statistics as st, datetime as dt, urllib.request, urllib.error
ROOT = "/home/user/polymarket-lab"
RAW = f"{ROOT}/data/r3/pnl_raw"  # one directory per wallet
OUT = f"{ROOT}/studies/gaps/rewards_yield_map/out/wallets_daily.csv"
UA = "research-probe/1.0"
URL = "https://data-api.polymarket.com/v2/user-pnl?user={}&interval=all&fidelity=1d"
FIRST = dt.date(2026, 11, 10)
B = (dt.date(2026, 11, 10), dt.date(2026, 11, 24)); A = (dt.date(2026, 11, 25), dt.date(2026, 11, 30))
MET = ["reward", "trade", "fees", "rebates", "net"]

def wallets():
    ws = json.load(open(f"{ROOT}/data/r3/reward_wallets.json"))
    for w in ws:  # empty or address-like profile names -> short address
        n = (w.get("name") or "").strip()
        w["name"] = n if n and not n.lower().startswith(("0x", "1x")) else w["w"][:8] + ".." + w["w"][-4:]
    return ws

def fetch(stop):
    gap, pause_extra, n429 = 2.0, 0, 0
    for w in wallets():
        d = f"{RAW}/{w['w']}"; f = f"{d}/points.json"
        if os.path.exists(f): continue
        while True:
            if time.time() >= stop: print("stop time reached"); return
            try:
                req = urllib.request.Request(URL.format(w["w"]), headers={"User-Agent": UA, "Accept": "application/json"})
                body = urllib.request.urlopen(req, timeout=60).read()
                os.makedirs(d, exist_ok=True); open(f, "wb").write(body); break
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    n429 += 1; ra = int(e.headers.get("Retry-After") or 0)
                    time.sleep(max(90, ra)); gap = 10.0
                    if n429 >= 3 and gap >= 10: print("429 repeats, stop"); return
                    continue
                if e.code == 403: print("403 final"); return
                print("http", e.code, w["name"]); break
            except Exception as e:
                print("err", w["name"], e); time.sleep(5); break
        time.sleep(gap)

def val(p, k): return p.get(k) or 0.0

def daily(points):
    pts = sorted(points, key=lambda x: x["timestamp"])
    rows = []
    for a, b in zip(pts, pts[1:]):
        day = dt.datetime.fromtimestamp(a["timestamp"], dt.timezone.utc)
        if day.hour or day.minute or day.second or day.date() < FIRST: continue
        dl = lambda k: val(b, k) - val(a, k)
        reb = dl("maker_rebate") + dl("taker_rebate"); rew = dl("reward_income"); net = dl("economic_pnl")
        end = dt.datetime.fromtimestamp(b["timestamp"], dt.timezone.utc)
        partial = not (end.hour == 0 and end.minute == 0 and end.second == 0)
        rows.append(dict(day=day.date(), reward=rew, trade=net - rew - reb, fees=dl("fees"), rebates=reb, net=net, partial=partial,
                         hours=round((b["timestamp"] - a["timestamp"]) / 3600, 1)))
    return rows

def vol30(points):
    pts = sorted(points, key=lambda x: x["timestamp"]); last = pts[-1]
    t0 = last["timestamp"] - 30 * 86400
    ref = [p for p in pts if p["timestamp"] <= t0]
    if not ref or last.get("volume_usdc") is None or ref[-1].get("volume_usdc") is None: return None
    return last["volume_usdc"] - ref[-1]["volume_usdc"]

def mean(x): return sum(x) / len(x) if x else None

def report():
    allrows, summ = [], []
    for w in wallets():
        f = f"{RAW}/{w['w']}/points.json"
        if not os.path.exists(f): summ.append(dict(name=w["name"], missing=True)); continue
        pts = (json.load(open(f)).get("data") or {}).get("points") or []
        if not pts: summ.append(dict(name=w["name"], missing=True)); continue
        rows = daily(pts)
        for r in rows: allrows.append(dict(wallet=w["w"], name=w["name"], **r))
        full = [r for r in rows if not r["partial"]]
        sel = lambda rng: [r for r in full if rng[0] <= r["day"] <= rng[1]]
        s = dict(name=w["name"], missing=False, vol30=vol30(pts), nb=len(sel(B)), na=len(sel(A)))
        for m in MET:
            s["b_" + m] = mean([r[m] for r in sel(B)]); s["a_" + m] = mean([r[m] for r in sel(A)])
        s["ratio"] = s["a_reward"] / s["b_reward"] if s["b_reward"] else None
        s["small"] = (s["vol30"] < 100000) if s["vol30"] is not None else (s["b_reward"] is not None and s["b_reward"] < 200)
        s["small_by"] = "volume" if s["vol30"] is not None else "reward"
        summ.append(s)
    with open(OUT, "w", newline="") as fh:
        c = csv.writer(fh); c.writerow(["wallet", "name", "day_utc", "reward_income", "trade_result", "fees", "rebates", "net", "partial_day", "hours_covered"])
        for r in allrows:
            c.writerow([r["wallet"], r["name"], r["day"], *(round(r[m], 2) for m in MET), r["partial"], r["hours"]])
    ok = [s for s in summ if not s["missing"] and s["nb"] and s["na"]]
    lines = ["| wallet | small | vol30 USD | reward before | reward after | ratio | trade before | trade after | fees before | fees after | rebates before | rebates after | net before | net after |", "|" + "---|" * 14]
    for s in sorted(ok, key=lambda s: (not s["small"], s["name"].lower())):
        v = "n/a" if s["vol30"] is None else f"{s['vol30']:,.0f}"
        g = lambda k: f"{s[k]:,.0f}"
        lines.append(f"| {s['name']} | {'yes' if s['small'] else 'no'} | {v} | {g('b_reward')} | {g('a_reward')} | {'n/a' if s['ratio'] is None else format(s['ratio'], '.2f')} | {g('b_trade')} | {g('a_trade')} | {g('b_fees')} | {g('a_fees')} | {g('b_rebates')} | {g('a_rebates')} | {g('b_net')} | {g('a_net')} |")
    open(f"{ROOT}/studies/gaps/rewards_yield_map/out/wallets_table.md", "w").write("\n".join(lines) + "\n")
    sm = [s for s in ok if s["small"]]
    res = dict(n_total=len(summ), n_ok=len(ok), n_missing=len(summ) - len(ok), n_small=len(sm))
    if sm:
        dn = [s["a_net"] - s["b_net"] for s in sm]; an = [s["a_net"] for s in sm]
        res.update(small_a_net_median=st.median(an), small_a_net_min=min(an), small_a_net_max=max(an),
                   small_delta_net_median=st.median(dn), small_delta_min=min(dn), small_delta_max=max(dn),
                   n_net_up=sum(d > 0 for d in dn), n_net_positive_after=sum(a > 0 for a in an),
                   loss_share_pooled=-sum(s["a_trade"] for s in sm) / sum(s["a_reward"] for s in sm),
                   loss_share_median=st.median([-s["a_trade"] / s["a_reward"] for s in sm if s["a_reward"]]),
                   loss_share_before_pooled=-sum(s["b_trade"] for s in sm) / sum(s["b_reward"] for s in sm),
                   ratio_median=st.median([s["ratio"] for s in sm if s["ratio"] is not None]),
                   small_by_volume=sum(s["small_by"] == "volume" for s in sm))
    res["missing"] = [s["name"] for s in summ if s["missing"]]
    res["short_window"] = [(s["name"], s["nb"], s["na"]) for s in summ if not s["missing"] and not (s["nb"] and s["na"])]
    print(json.dumps(res, indent=1, default=str))

if __name__ == "__main__":
    if sys.argv[1] == "fetch": fetch(float(sys.argv[2]))
    else: report()
