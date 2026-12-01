"""RND2-01 independent audit: recompute every deciding number from the executor's downloaded inputs.

Own code; nothing is imported from the executor's scripts. Inputs (read only):
  data/r01_era5_gistemp/ladders.csv, prices.jsonl, raw/era5_monthly_global.csv,
  raw/volgat_gistemp_monthly.csv, raw/gh_datasets_monthly.csv
Run: python3 -I audit_recompute.py <repo root>
"""
import csv, json, math, sys, re, calendar, datetime as dt
import numpy as np

ROOT = sys.argv[1]
D = ROOT + "/data/r01_era5_gistemp/"
OUT = ROOT + "/studies/gaps/round2/r01_era5_gistemp/audit/"


def Phi(x):
    if x == math.inf:
        return 1.0
    if x == -math.inf:
        return 0.0
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


# ---------- series ----------
era5 = {}
for line in open(D + "raw/era5_monthly_global.csv"):
    if line.startswith("#") or line.startswith("date"):
        continue
    f = line.strip().split(",")
    y, m = int(f[0][:4]), int(f[0][5:7])
    era5[(y, m)] = float(f[3])  # anom_1991_2020

gis = {}
for row in csv.DictReader(open(D + "raw/volgat_gistemp_monthly.csv")):
    gis[(int(row["date"][:4]), int(row["date"][5:7]))] = float(row["value"])

gis_old = {}
for row in csv.DictReader(open(D + "raw/gh_datasets_monthly.csv")):
    if row["Source"] == "GISTEMP":
        gis_old[(int(row["Year"][:4]), int(row["Year"][5:7]))] = float(row["Mean"])


def prev(ym, k):
    y, m = ym
    i = y * 12 + (m - 1) - k
    return (i // 12, i % 12 + 1)


def fit(ym):
    xs, ys = [], []
    for k in range(1, 121):
        p = prev(ym, k)
        xs.append(era5[p]); ys.append(gis[p])
    x = np.array(xs); y = np.array(ys)
    b, a = np.polyfit(x, y, 1)
    res = y - (a + b * x)
    s = math.sqrt((res ** 2).sum() / (len(x) - 2))
    return a, b, s


# ---------- ladders ----------
rows = list(csv.DictReader(open(D + "ladders.csv")))
prices = {}
for line in open(D + "prices.jsonl"):
    o = json.loads(line)
    prices[o["cid"]] = o

ladders = {}
for r in rows:
    ladders.setdefault(r["event"], []).append(r)


def entry_ts(y, m, day=7, hour=12):
    y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
    return int(dt.datetime(y2, m2, day, hour, tzinfo=dt.timezone.utc).timestamp())


def price_at(cid, ts):
    pts = prices[cid]["pts"]
    best = None
    for t, p in pts:
        if t <= ts:
            if best is None or t >= best[0]:
                best = (t, p)
    return best


num = re.compile(r"(\d+\.\d+)")


def temp_bounds(b):
    b = b.replace("ºC", "").strip()
    v = [round(float(z) * 100) for z in num.findall(b)]
    if b.startswith("<"):
        return (-math.inf, (v[0] - 1 + 0.5) / 100)
    if b.startswith(">"):
        return ((v[0] + 1 - 0.5) / 100, math.inf)
    return ((v[0] - 0.5) / 100, (v[1] + 0.5) / 100)


def rank_probs(y, m, mu, s, buckets):
    earlier = []
    for yy in range(1880, y):
        v = gis.get((yy, m)) if yy >= 1999 else gis_old.get((yy, m))
        if v is not None:
            earlier.append(v)
    e = sorted(earlier, reverse=True)
    v1, v2, v3 = e[0], e[1], e[2]
    # rank 1 iff rounded >= v1 ; rank2 iff v2 <= r < v1 ...
    c = lambda t: Phi((t - 0.005 - mu) / s)
    P = {1: 1 - c(v1), 2: c(v1) - c(v2), 3: c(v2) - c(v3), 4: c(v3)}
    out = []
    for b in buckets:
        b = b.strip()
        k = 1 if b.startswith("1st") else 2 if b.startswith("2nd") else 3 if b.startswith("3rd") else 4
        out.append(P[k])
    return out, (v1, v2, v3)


def run(day=7, hour=12):
    res = []
    for ev, rs in ladders.items():
        y, m, typ = int(rs[0]["year"]), int(rs[0]["month"]), rs[0]["type"]
        a, b, s = fit((y, m))
        mu = a + b * era5[(y, m)]
        ts = entry_ts(y, m, day, hour)
        buckets = [r["bucket"] for r in rs]
        yv = [int(float(r["final_yes"])) for r in rs]
        if typ == "temp":
            pm = []
            for bk in buckets:
                lo, hi = temp_bounds(bk)
                pm.append(Phi((hi - mu) / s) - Phi((lo - mu) / s))
            thr = None
        else:
            pm, thr = rank_probs(y, m, mu, s, buckets)
        pp, stale = [], []
        for r in rs:
            q = price_at(r["cid"], ts)
            pp.append(None if q is None else q[1])
            stale.append(None if q is None else ts - q[0])
        usable = sum(yv) == 1 and all(p is not None for p in pp)
        L = dict(ev=ev, y=y, m=m, typ=typ, a=a, b=b, s=s, mu=mu, ts=ts, buckets=buckets, y01=yv, pm=pm, pp=pp,
                 stale=stale, usable=usable, closed=rs[0]["closed_time"], thr=thr)
        if usable:
            S = sum(pp)
            L["psum"] = S
            L["bm"] = sum((p - o) ** 2 for p, o in zip(pm, yv))
            L["bk"] = sum((p / S - o) ** 2 for p, o in zip(pp, yv))
            L["bk_raw"] = sum((p - o) ** 2 for p, o in zip(pp, yv))
            L["p_real"] = pp[yv.index(1)]
            net, trades = 0.0, []
            for r, p_m, p, o in zip(rs, pm, pp, yv):
                if p <= 0 or p >= 1:
                    continue
                if round(p_m, 6) - round(p, 6) >= 0.10 - 1e-12:
                    rate = float(r["fee_rate"]) if r["fee_rate"] else 0.01
                    sh = 20.0 / p
                    fee = rate * p * (1 - p) * sh
                    n = sh * (o - p) - fee
                    net += n
                    trades.append((r["bucket"], p_m, p, o, n, fee))
            L["net"] = net; L["trades"] = trades
        res.append(L)
    return res


def summarise(res, label):
    U = [L for L in res if L["usable"]]
    U.sort(key=lambda L: (L["y"], L["m"], L["ev"]))
    N = len(U)
    months = sorted(set((L["y"], L["m"]) for L in res))
    s_by_month = {}
    for L in res:
        s_by_month[(L["y"], L["m"])] = L["s"]
    k1 = float(np.mean(list(s_by_month.values())))
    wins = sum(1 for L in U if L["bm"] < L["bk"])
    wins_raw = sum(1 for L in U if L["bm"] < L["bk_raw"])
    hit = [L["p_real"] >= 0.8 for L in U]
    k3 = sum(hit) / N
    # by month: all ladders hit / any hit / rank-or-temp separately
    bym_all, bym_any, bym_temp = 0, 0, 0
    mlist = sorted(set((L["y"], L["m"]) for L in U))
    for ym in mlist:
        h = [L["p_real"] >= 0.8 for L in U if (L["y"], L["m"]) == ym]
        ht = [L["p_real"] >= 0.8 for L in U if (L["y"], L["m"]) == ym and L["typ"] == "temp"]
        bym_all += all(h); bym_any += any(h); bym_temp += all(ht) if ht else 0
    nets = np.array([L["net"] for L in U])
    rng = np.random.default_rng(7)
    bs = [nets[rng.integers(0, N, N)].mean() for _ in range(2000)]
    ntr = sum(len(L["trades"]) for L in U)
    nwin = sum(t[3] for L in U for t in L["trades"])
    fees = sum(t[5] for L in U for t in L["trades"])
    out = dict(label=label, N=N, months=len(months), K1_mean_s=round(k1, 4), K1_max_s=round(max(s_by_month.values()), 4),
               K2_model_better=wins, K2_model_better_raw=wins_raw,
               brier_model=round(float(np.mean([L["bm"] for L in U])), 4),
               brier_mkt=round(float(np.mean([L["bk"] for L in U])), 4),
               brier_mkt_raw=round(float(np.mean([L["bk_raw"] for L in U])), 4),
               K3_ladders=f"{sum(hit)}/{N}={k3:.3f}", K3_month_all=f"{bym_all}/{len(mlist)}",
               K3_month_any=f"{bym_any}/{len(mlist)}", K3_month_temp_only=f"{bym_temp}/{len(mlist)}",
               K4_total=round(float(nets.sum()), 2), K4_mean=round(float(nets.mean()), 2),
               boot5=round(float(np.percentile(bs, 5)), 2), boot95=round(float(np.percentile(bs, 95)), 2),
               trades=ntr, trade_wins=int(nwin), fees=round(fees, 2), ladders_traded=sum(1 for L in U if L["trades"]),
               max_stale_h=round(max(x for L in U for x in L["stale"]) / 3600, 2),
               entry_after_close=sum(1 for L in res if L["ts"] >= int(dt.datetime.fromisoformat(L["closed"].replace("+00", "+00:00")).timestamp())))
    h = N // 2
    out["half1_net"] = round(float(nets[:h].sum()), 2); out["half2_net"] = round(float(nets[h:].sum()), 2)
    ab = np.sort(np.abs(nets))[::-1]
    out["top1_3_10"] = [round(float(ab[:k].sum() / ab.sum()), 3) for k in (1, 3, 10)]
    out["pos_ladders"] = sorted([round(float(x), 2) for x in nets if x > 0])
    return out, U


if __name__ == "__main__":
    res, U = None, None
    allout = []
    for day, hour, lab in [(7, 12, "frozen entry 7th 12:00 UTC"), (5, 12, "sensitivity 5th 12:00"),
                           (3, 12, "sensitivity 3rd 12:00")]:
        r = run(day, hour)
        o, u = summarise(r, lab)
        allout.append(o)
        if day == 7:
            res, U = r, u
        print(json.dumps(o))
    with open(OUT + "audit_numbers.json", "w") as f:
        json.dump(allout, f, indent=1)
    with open(OUT + "audit_ladders.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["event", "ym", "type", "s", "mu", "brier_model", "brier_mkt_norm", "brier_mkt_raw", "psum",
                    "p_realised", "trades", "net", "max_stale_h"])
        for L in U:
            w.writerow([L["ev"], f"{L['y']}-{L['m']:02d}", L["typ"], round(L["s"], 4), round(L["mu"], 4),
                        round(L["bm"], 5), round(L["bk"], 5), round(L["bk_raw"], 5), round(L["psum"], 4),
                        L["p_real"], len(L["trades"]), round(L["net"], 2), round(max(L["stale"]) / 3600, 2)])
