"""Part B (written last): P(2026 is rank 1) from exact Jan-Oct GISS, estimated Nov, modelled Dec. Not a trade."""
import sys, json, math, datetime as dt, csv
import numpy as np
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r01_era5_gistemp")
import common as C, model as M
era = M.load_era5(); volg = M.load_volgat()
# daily ERA5 anomalies
daily = {}
for l in open(C.DATA + "/raw/era5_daily_global.csv"):
    if l.startswith("#") or l.startswith("date") or not l.strip(): continue
    p = l.strip().split(","); daily[p[0]] = (float(p[3]), p[6])
nov = [v[0] for k, v in daily.items() if k.startswith("2026-11")]
nov_days = len(nov); era_nov = float(np.mean(nov))
# check of the "daily mean = monthly anomaly" approximation on Oct 2026 and a few earlier months
chk = []
for k in [(2026, 10), (2026, 9), (2026, 8), (2025, 11), (2025, 10)]:
    dd = [v[0] for kk, v in daily.items() if kk.startswith(f"{k[0]}-{k[1]:02d}")]
    chk.append((k, round(float(np.mean(dd)), 4), era[k]["anom"], round(float(np.mean(dd)) - era[k]["anom"], 4), len(dd)))
# fit for Nov and Dec 2026: window 2016-11..2026-10 (120 months ending Oct 2026)
a, b, s = M.fit(era, volg, 2026, 11)
# Dec uses the same window (no newer data)
ks = sorted(era)
ks = [k for k in ks if (1996, 1) <= k <= (2026, 10)]
ch = np.array([era[ks[i + 1]]["anom"] - era[ks[i]]["anom"] for i in range(len(ks) - 1)])
sd_ch = float(ch.std(ddof=1))
ytd = [volg[(2026, m)] for m in range(1, 11)]
annual = {y: float(np.mean([round(volg[(y, m)], 2) for m in range(1, 13)])) for y in range(1999, 2026)}
ann_r = {y: round(v * 100) / 100 for y, v in annual.items()}
prev = sorted(ann_r.values(), reverse=True)[:3]
rng = np.random.default_rng(7); n = 200000
era_dec = era_nov + rng.normal(0, sd_ch, n)
g_nov = a + b * era_nov + rng.normal(0, s, n)
g_dec = a + b * era_dec + rng.normal(0, s, n)
tot = (sum(round(v * 100) / 100 for v in ytd) + np.round(g_nov * 100) / 100 + np.round(g_dec * 100) / 100) / 12
tot = np.round(tot * 100) / 100
p1 = float((tot >= prev[0]).mean()); p2 = float(((tot < prev[0]) & (tot >= prev[1])).mean()); p3 = float(((tot < prev[1]) & (tot >= prev[2])).mean()); p4 = float((tot < prev[2]).mean())
# needed December GISS at central Nov estimate: annual rounds to >= record  <=> mean >= record - 0.005
g_nov_c = a + b * era_nov
need_total = (prev[0] - 0.005) * 12
need_dec_giss = need_total - sum(ytd) - g_nov_c
need_dec_era = (need_dec_giss - a) / b
# also: needed Nov+Dec average
res = dict(clock_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S"), era_nov_mean_1_28=era_nov, nov_days=nov_days, last_day_status=daily["2026-11-28"][1], a=a, b=b, s=s, sd_month_change=sd_ch,
           ytd_sum=sum(ytd), ytd_mean=sum(ytd) / 10, record_year=max(ann_r, key=ann_r.get), record=prev[0], top3=prev, giss_nov_central=g_nov_c, p1=p1, p2=p2, p3=p3, p4plus=p4,
           need_dec_giss=need_dec_giss, need_dec_era5_anom=need_dec_era, annual_top=sorted(ann_r.items(), key=lambda kv: -kv[1])[:6], daily_vs_monthly_check=chk,
           dec_era_clim_anom_last_year=era[(2025, 12)]["anom"], dec_giss_last_year=volg[(2025, 12)])
json.dump(res, open(C.OUT + "/partB_numbers.json", "w"), indent=1, default=float)
print(json.dumps(res, indent=1, default=float))
