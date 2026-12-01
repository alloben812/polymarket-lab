"""Step 5: model probabilities, Brier, trading rule, verdict numbers (frozen rules of NOTES_IMPL.frozen.md)."""
import sys, json, csv, math, collections
import numpy as np
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r01_era5_gistemp")
import common as C, model as M

era = M.load_era5(); volg = M.load_volgat(); dsets = M.load_datasets()
giss_all = dict(dsets); giss_all.update(volg)       # Volgat wins for 1999 onwards
rows = list(csv.DictReader(open(C.DATA + "/ladders.csv")))
prices = {}
for l in open(C.DATA + "/prices.jsonl"):
    d = json.loads(l); prices[d["cid"]] = d
TARGETS = [(2024, 9)]
while TARGETS[-1] != (2026, 10):
    y, m = TARGETS[-1]; TARGETS.append((y + 1, 1) if m == 12 else (y, m + 1))
fits = {k: M.fit(era, volg, k[0], k[1]) for k in TARGETS}

# ---- K1 numbers and fit table
fit_rows = []
for k in TARGETS:
    a, b, s = fits[k]
    mu = a + b * era[k]["anom"]
    fit_rows.append(dict(month=f"{k[0]}-{k[1]:02d}", a=round(a, 4), b=round(b, 4), s=round(s, 4), era5_anom=era[k]["anom"], pred=round(mu, 4), giss=volg[k], err=round(volg[k] - mu, 4)))
K1_mean_s = float(np.mean([r["s"] for r in fit_rows]))
oos = np.array([r["err"] for r in fit_rows])
oos_rmse = float(np.sqrt((oos ** 2).mean()))

# ---- ladders
ev = collections.OrderedDict()
for r in rows:
    ev.setdefault(r["event"], []).append(r)
RANKIDX = lambda t: 0 if t.startswith("1st") else 1 if t.startswith("2nd") else 2 if t.startswith("3rd") else 3
ladder_rows, trade_rows, mid_rows, excluded = [], [], [], []
for slug, ms in ev.items():
    y, mo, typ = int(ms[0]["year"]), int(ms[0]["month"]), ms[0]["type"]
    ys = [float(r["final_yes"]) for r in ms]
    n_yes = sum(1 for v in ys if v == 1.0); n_bad = sum(1 for v in ys if v not in (0.0, 1.0))
    reason = None
    if n_bad or n_yes != 1: reason = f"resolution not exact 0/1 with one Yes (yes={n_yes}, nonbinary={n_bad})"
    px = {}
    for r in ms:
        d = prices.get(r["cid"])
        if not d or not d["pts"]: px[r["cid"]] = None
        else:
            t, p = d["pts"][-1]
            px[r["cid"]] = (p, d["entry"] - t, d["fid"])
    if reason is None and any(v is None for v in px.values()):
        reason = "unpriced bucket(s): " + ",".join(r["bucket"] for r in ms if px[r["cid"]] is None)
    # model probs
    a, b, s = fits[(y, mo)]
    mu = a + b * era[(y, mo)]["anom"]
    if typ == "temp":
        pm = []
        for r in ms:
            lo, hi = M.parse_bucket(r["bucket"], r["question"])
            r["_lo"], r["_hi"] = lo, hi
            pm.append(M.bucket_prob(lo, hi, mu, s))
    else:
        prev = [giss_all[(yy, mo)] for yy in range(1880, y) if (yy, mo) in giss_all]
        rp = M.rank_probs(prev, mu, s)
        pm = [rp[RANKIDX(r["bucket"])] for r in ms]
    if reason:
        excluded.append((slug, reason)); continue
    p_mkt = np.array([px[r["cid"]][0] for r in ms]); y_arr = np.array(ys); pm = np.array(pm)
    bm = float(((pm - y_arr) ** 2).sum()); bk_raw = float(((p_mkt - y_arr) ** 2).sum()); bk_norm = float(((p_mkt / p_mkt.sum() - y_arr) ** 2).sum())
    real_mid = float(p_mkt[y_arr == 1][0])
    net = 0.0; ntr = 0
    for r, p, q, yy in zip(ms, p_mkt, pm, y_arr):
        if not (0 < p < 1): continue
        if round(float(q) - float(p), 6) >= 0.10:
            rate = float(r["fee_rate"]) if r["fee_rate"] not in ("", None) else 0.01
            sh = 20.0 / p; fee = sh * rate * p * (1 - p); pnl = sh * (yy - p) - fee
            net += pnl; ntr += 1
            trade_rows.append(dict(event=slug, type=typ, month=f"{y}-{mo:02d}", bucket=r["bucket"], price=p, model=round(float(q), 4), shares=round(sh, 3), fee=round(fee, 4), won=int(yy), net=round(pnl, 4)))
    ladder_rows.append(dict(event=slug, type=typ, month=f"{y}-{mo:02d}", n_buckets=len(ms), mu=round(mu, 4), s=round(s, 4), brier_model=round(bm, 5), brier_mkt_norm=round(bk_norm, 5),
                            brier_mkt_raw=round(bk_raw, 5), mkt_sum=round(float(p_mkt.sum()), 4), realised_mid=round(real_mid, 4), hit08=int(real_mid >= 0.8), n_trades=ntr, net=round(net, 4),
                            max_age_h=round(max(px[r["cid"]][1] for r in ms) / 3600, 1), median_age_h=round(float(np.median([px[r["cid"]][1] for r in ms])) / 3600, 1),
                            fid=max(px[r["cid"]][2] for r in ms), volume=round(sum(float(r["volume"] or 0) for r in ms))))
    if typ == "temp":
        w = [r for r in ms if float(r["final_yes"]) == 1.0][0]
        if w["_lo"] is not None and w["_hi"] is not None:
            midv = (w["_lo"] + w["_hi"]) / 200
            mid_rows.append(dict(event=slug, month=f"{y}-{mo:02d}", bucket=w["bucket"], midpoint=midv, pred=round(mu, 4), err=round(midv - mu, 4), revised=volg[(y, mo)]))

N = len(ladder_rows)
L = ladder_rows
wins = sum(1 for r in L if r["brier_model"] < r["brier_mkt_norm"]); wins_raw = sum(1 for r in L if r["brier_model"] < r["brier_mkt_raw"])
d_norm = np.array([r["brier_model"] - r["brier_mkt_norm"] for r in L]); d_raw = np.array([r["brier_model"] - r["brier_mkt_raw"] for r in L])
hit_share = sum(r["hit08"] for r in L) / N
bymonth = collections.defaultdict(list)
for r in L: bymonth[r["month"]].append(r["hit08"])
hit_month = sum(1 for v in bymonth.values() if all(v)) / len(bymonth)
nets = np.array([r["net"] for r in L]); total = float(nets.sum()); mean_net = float(nets.mean())
rng = np.random.default_rng(7)
bs = np.array([nets[rng.integers(0, N, N)].mean() for _ in range(2000)])
lo5, hi95 = float(np.percentile(bs, 5)), float(np.percentile(bs, 95))

def block(sub):
    n = len(sub)
    if n == 0: return dict(n=0)
    nn = np.array([r["net"] for r in sub])
    return dict(n=n, wins=sum(1 for r in sub if r["brier_model"] < r["brier_mkt_norm"]), mean_dBrier_norm=float(np.mean([r["brier_model"] - r["brier_mkt_norm"] for r in sub])),
                mean_dBrier_raw=float(np.mean([r["brier_model"] - r["brier_mkt_raw"] for r in sub])), hit08=float(np.mean([r["hit08"] for r in sub])),
                n_trades=sum(r["n_trades"] for r in sub), total_net=float(nn.sum()), mean_net=float(nn.mean()), ladders_with_trade=sum(1 for r in sub if r["n_trades"]))
Ls = sorted(L, key=lambda r: (r["month"], r["event"]))
h = (N + 1) // 2
res = dict(N_usable=N, N_events_total=len(ev), excluded=excluded, K1_mean_s=K1_mean_s, K1_median_s=float(np.median([r["s"] for r in fit_rows])), K1_max_s=max(r["s"] for r in fit_rows),
           oos_rmse_revised=oos_rmse, midpoint_n=len(mid_rows), midpoint_rmse=float(np.sqrt(np.mean([r["err"] ** 2 for r in mid_rows]))) if mid_rows else None,
           midpoint_sd=float(np.std([r["err"] for r in mid_rows], ddof=1)) if mid_rows else None, midpoint_mean_err=float(np.mean([r["err"] for r in mid_rows])) if mid_rows else None,
           K2_wins_norm=wins, K2_wins_raw=wins_raw, mean_dBrier_norm=float(d_norm.mean()), mean_dBrier_raw=float(d_raw.mean()),
           mean_brier_model=float(np.mean([r["brier_model"] for r in L])), mean_brier_mkt_norm=float(np.mean([r["brier_mkt_norm"] for r in L])), mean_brier_mkt_raw=float(np.mean([r["brier_mkt_raw"] for r in L])),
           K3_hit_share=hit_share, K3_hit_share_by_month=hit_month, n_months=len(bymonth),
           K4_total_net=total, mean_net_per_event=mean_net, boot5=lo5, boot95=hi95, n_trades=len(trade_rows), ladders_with_trade=sum(1 for r in L if r["n_trades"]),
           spent=20.0 * len(trade_rows), by_type={t: block([r for r in L if r["type"] == t]) for t in ("temp", "rank")}, first_half=block(Ls[:h]), second_half=block(Ls[h:]),
           first_half_months=(Ls[0]["month"], Ls[h - 1]["month"]), second_half_months=(Ls[h]["month"], Ls[-1]["month"]),
           n_stale_gt24h=sum(1 for r in L if r["max_age_h"] > 24), n_fid720=sum(1 for r in L if r["fid"] == 720))
ab = np.sort(np.abs(nets))[::-1]; tot_abs = ab.sum()
res["conc_abs"] = {k: float(ab[:k].sum() / tot_abs) if tot_abs else None for k in (1, 3, 10)}
pos = np.sort(nets)[::-1]
res["top_pos_net"] = [float(x) for x in pos[:10]]
json.dump(res, open(C.OUT + "/verdict_numbers.json", "w"), indent=1, default=float)
def wcsv(name, rs):
    if not rs: return
    with open(C.OUT + "/" + name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rs[0].keys())); w.writeheader(); w.writerows(rs)
wcsv("fits.csv", fit_rows); wcsv("ladders_summary.csv", L); wcsv("trades.csv", trade_rows); wcsv("midpoint_check.csv", mid_rows)
print(json.dumps(res, indent=1, default=float))
