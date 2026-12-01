import csv, json, sys, numpy as np, collections
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r01_era5_gistemp")
import common as C, model as M
L = list(csv.DictReader(open(C.OUT + "/ladders_summary.csv"))); T = list(csv.DictReader(open(C.OUT + "/trades.csv"))); F = list(csv.DictReader(open(C.OUT + "/fits.csv")))
R = json.load(open(C.OUT + "/verdict_numbers.json"))
out = {}
# trades
nt = len(T); won = sum(int(t["won"]) for t in T)
out["trades"] = dict(n=nt, won=won, hit=won / nt, mean_price=float(np.mean([float(t["price"]) for t in T])), mean_model=float(np.mean([float(t["model"]) for t in T])),
                     gross_before_fee=sum(float(t["net"]) + float(t["fee"]) for t in T), fees=sum(float(t["fee"]) for t in T), total=sum(float(t["net"]) for t in T))
out["trades_by_type"] = {ty: dict(n=sum(1 for t in T if t["type"] == ty), won=sum(int(t["won"]) for t in T if t["type"] == ty), net=sum(float(t["net"]) for t in T if t["type"] == ty)) for ty in ("temp", "rank")}
# ladders whose price sum is far from 1
out["sum_off"] = [(l["event"][:40], l["month"], l["mkt_sum"], l["net"]) for l in L if not (0.9 <= float(l["mkt_sum"]) <= 1.1)]
ex = [l for l in L if 0.9 <= float(l["mkt_sum"]) <= 1.1]
out["net_if_sum_ok"] = dict(n=len(ex), total=sum(float(l["net"]) for l in ex), mean=float(np.mean([float(l["net"]) for l in ex])))
out["brier_by_type"] = {ty: dict(model=float(np.mean([float(l["brier_model"]) for l in L if l["type"] == ty])), mkt=float(np.mean([float(l["brier_mkt_norm"]) for l in L if l["type"] == ty]))) for ty in ("temp", "rank")}
# model error in sigma units
err = np.array([float(f["err"]) for f in F]); s = np.array([float(f["s"]) for f in F])
out["err"] = dict(mean=float(err.mean()), sd=float(err.std(ddof=1)), rmse=float(np.sqrt((err ** 2).mean())), frac_gt1s=float((abs(err) > s).mean()), frac_gt2s=float((abs(err) > 2 * s).mean()), min=float(err.min()), max=float(err.max()))
# hindsight: how often the highest model bucket won (temp ladders)
ages = [float(l["max_age_h"]) for l in L]; out["age"] = dict(max=max(ages), median=float(np.median([float(l["median_age_h"]) for l in L])))
# market hit by type and by month
out["hit_type"] = {ty: float(np.mean([int(l["hit08"]) for l in L if l["type"] == ty])) for ty in ("temp", "rank")}
out["market_realised_mid_mean"] = float(np.mean([float(l["realised_mid"]) for l in L]))
out["sizes"] = dict(markets=sum(int(l["n_buckets"]) for l in L), ladders=len(L), months=len({l["month"] for l in L}), vol=sum(float(l["volume"]) for l in L))
# vintage check
volg = M.load_volgat(); ds = M.load_datasets(); com = [k for k in volg if k in ds]
dif = np.array([volg[k] - ds[k] for k in com]); out["vintage"] = dict(n=len(com), nonzero=int((dif != 0).sum()), maxabs=float(abs(dif).max()), mean=float(dif.mean()))
# fit on both vintages, in-sample s difference for target months (datasets covers to 2025-12 only: months <= 2026-01 use it)
era = M.load_era5(); ss = []
for k in [(2025, 6), (2025, 12), (2026, 1)]:
    a1, b1, s1 = M.fit(era, volg, *k); a2, b2, s2 = M.fit(era, ds, *k); ss.append((k, round(s1, 4), round(s2, 4), round(b1, 4), round(b2, 4)))
out["fit_two_vintages"] = ss
json.dump(out, open(C.OUT + "/extra_tables.json", "w"), indent=1, default=float)
print(json.dumps(out, indent=1, default=float))
