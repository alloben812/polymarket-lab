"""Extra audit checks (own code): halves 22/21 at the year boundary, entry proxy from the observed resolution day,
per-ladder comparison with the executor's out/ladders_summary.csv.
Run: python3 -I audit_extra.py <repo root>   (imports only the auditor's own audit_recompute.py)"""
import sys, os, csv, json, datetime as dt
sys.argv = [sys.argv[0], sys.argv[1]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import audit_recompute as A

res = A.run(7, 12)
U = sorted([L for L in res if L["usable"]], key=lambda L: (L["y"], L["m"]))
h1 = [L for L in U if L["y"] * 100 + L["m"] <= 202512]
h2 = [L for L in U if L["y"] * 100 + L["m"] > 202512]
print("halves by year boundary", len(h1), round(sum(L["net"] for L in h1), 2), sum(L["bm"] < L["bk"] for L in h1),
      len(h2), round(sum(L["net"] for L in h2), 2), sum(L["bm"] < L["bk"] for L in h2))
print("K3 by type", {t: f"{sum(L['p_real']>=0.8 for L in U if L['typ']==t)}/{sum(L['typ']==t for L in U)}" for t in ("temp", "rank")})
print("trade wins by type", {t: (sum(len(L['trades']) for L in U if L['typ']==t), sum(x[3] for L in U if L['typ']==t for x in L['trades'])) for t in ("temp", "rank")})
print("mean trade price", round(np.mean([x[2] for L in U for x in L["trades"]]), 4),
      "mean model", round(np.mean([x[1] for L in U for x in L["trades"]]), 4))

# entry proxy: planned GISS date ~ min(observed resolution day, 10th) minus 3 days, 12:00 UTC
orig_entry = A.entry_ts
def run_proxy():
    out = []
    for L0 in res:
        cl = dt.datetime.fromisoformat(L0["closed"].replace("+00", "+00:00"))
        y, m = L0["y"], L0["m"]
        y2, m2 = (y + 1, 1) if m == 12 else (y, m + 1)
        g = min(cl.date(), dt.date(y2, m2, 10))
        e = dt.datetime(g.year, g.month, g.day, 12, tzinfo=dt.timezone.utc) - dt.timedelta(days=3)
        out.append((L0["ev"], int(e.timestamp())))
    return dict(out)
prox = run_proxy()
def entry_override(y, m, day=7, hour=12):
    return None
# rerun with per-ladder entry
res2 = []
for L0 in res:
    pass
saved = {}
for ev, rs in A.ladders.items():
    saved[ev] = prox[ev]
def entry_by_event(ev):
    return saved[ev]
# simple reimplementation for this variant
tot, wins, hits, nets = 0, 0, 0, []
bms, bks = [], []
for L in res:
    ts = saved[L["ev"]]
    rs = A.ladders[L["ev"]]
    pp = [A.price_at(r["cid"], ts) for r in rs]
    if any(q is None for q in pp):
        print("unpriced at proxy entry", L["ev"]); continue
    pp = [q[1] for q in pp]
    S = sum(pp)
    bm = L["bm"]; bk = sum((p / S - o) ** 2 for p, o in zip(pp, L["y01"]))
    bms.append(bm); bks.append(bk)
    wins += bm < bk
    hits += pp[L["y01"].index(1)] >= 0.8
    n = 0.0
    for r, pm, p, o in zip(rs, L["pm"], pp, L["y01"]):
        if 0 < p < 1 and round(pm, 6) - round(p, 6) >= 0.10 - 1e-12:
            rate = float(r["fee_rate"]) if r["fee_rate"] else 0.01
            sh = 20 / p
            n += sh * (o - p) - rate * p * (1 - p) * sh
    nets.append(n)
nets = np.array(nets)
rng = np.random.default_rng(7)
bs = [nets[rng.integers(0, len(nets), len(nets))].mean() for _ in range(2000)]
print("proxy entry (min(resolution day,10th)-3d 12:00): N", len(nets), "K2 wins", wins, "brier mkt", round(np.mean(bks), 4),
      "K3", f"{hits}/{len(nets)}", "K4 total", round(nets.sum(), 2), "boot5/95", round(np.percentile(bs, 5), 2), round(np.percentile(bs, 95), 2))
moved = sum(1 for ev in saved if saved[ev] != A.entry_ts(A.ladders[ev][0] and int(A.ladders[ev][0]['year']), int(A.ladders[ev][0]['month'])))
print("ladders whose proxy entry differs from the 7th:", moved)

# per-ladder comparison with the executor's table
ex = {r["event"] if "event" in r else r.get("slug"): r for r in csv.DictReader(open(A.ROOT + "/studies/gaps/round2/r01_era5_gistemp/out/ladders_summary.csv"))}
k = list(next(iter(ex.values())).keys())
print("executor columns", k)
