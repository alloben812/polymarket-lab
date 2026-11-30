"""Auditor: own aggregation of the study's event rows (decision cell and checks), not using analyze.py.
usage: python3 -I agg.py <study_data_dir> <games_csv> <out_json>"""
import sys, glob, json
import numpy as np, pandas as pd

S, gcsv, outp = sys.argv[1:4]
G = pd.read_csv(gcsv)
G["start"] = pd.to_datetime(G.start, utc=True)
EV = pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(f"{S}/ev/*.parquet"))], ignore_index=True)
EV = EV[(EV.kind == "primary") & EV.game_key.isin(set(G.game_key))].drop_duplicates(["token", "tdet_ms"])
o = {"events": int(len(EV)), "dup_rows_dropped": 0}
ok = EV.ok_d5
EV["net_exit"] = np.where(ok, EV.d5_b50_vexit - EV.d5_b50_cost - EV.d5_b50_fee - EV.d5_b50_xfee, 0.0)
EV["net_mid"] = np.where(ok, EV.d5_b50_vmid - EV.d5_b50_cost - EV.d5_b50_fee, 0.0)
EV["net_hold"] = np.where(ok, EV.d5_b50_vhold - EV.d5_b50_cost - EV.d5_b50_fee, 0.0)
EV["filled"] = ok & (EV.d5_b50_sh > 0)
o["filled"] = int(EV.filled.sum()); o["games_filled"] = int(EV[EV.filled].game_key.nunique())
o["total_exit"] = round(float(EV.net_exit.sum()), 2)
o["total_mid"] = round(float(EV.net_mid.sum(skipna=True)), 2)
o["total_hold"] = round(float(EV.net_hold.sum()), 2)
o["entry_fee"] = round(float(EV[EV.filled].d5_b50_fee.sum()), 1); o["exit_fee"] = round(float(EV[EV.filled].d5_b50_xfee.sum()), 1)
o["exit_unabs_fills"] = int((EV.filled & (EV.d5_b50_unabs > 1e-6)).sum())
o["exit_unabs_share_frac"] = round(float(EV[EV.filled].d5_b50_unabs.sum() / EV[EV.filled].d5_b50_sh.sum()), 4)
o["exit_where"] = EV[EV.filled].exit_where.value_counts().to_dict()
gt = EV.groupby("game_key").net_exit.sum().reindex(G.game_key, fill_value=0.0)
rng = np.random.default_rng(7)
arr = gt.to_numpy(); bs = arr[rng.integers(0, len(arr), (4000, len(arr)))].sum(1)
o["boot_ci"] = [round(float(np.percentile(bs, 2.5)), 0), round(float(np.percentile(bs, 97.5)), 0)]
Gs = G.sort_values("start").reset_index(drop=True)
h1 = set(Gs.game_key[: (len(Gs) + 1) // 2])
o["half1"] = round(float(gt[gt.index.isin(h1)].sum()), 1); o["half2"] = round(float(gt[~gt.index.isin(h1)].sum()), 1)
o["without_top3"] = round(float(gt.sum() - gt.sort_values().iloc[-3:].sum()), 1)
o["best_game"] = [gt.idxmax(), round(float(gt.max()), 1)]
o["games_pos"] = int((gt > 0).sum()); o["games_neg"] = int((gt < 0).sum())
# weekly (ISO week of the game start)
wk = G.set_index("game_key").start.dt.strftime("%G-W%V")
w = gt.groupby(wk.reindex(gt.index)).sum()
o["weeks"] = {k: round(float(v), 0) for k, v in w.items()}; o["weeks_positive"] = int((w > 0).sum()); o["n_weeks"] = int(len(w))
# adverse selection with the full-fill columns
ff = EV.ff_b50_vexit - EV.ff_b50_cost - EV.ff_b50_fee - EV.ff_b50_xfee
o["ff_filled_per_event"] = round(float(ff[EV.filled].mean()), 2); o["ff_unfilled_per_event"] = round(float(ff[~EV.filled & ok].mean()), 2)
# same, mid valuation, and the share of events whose mid 10 min later continued the move
cont = np.where(EV.dir > 0, EV.mid10 > EV.m0, EV.mid10 < EV.m0)
o["continued_frac_filled"] = round(float(np.nanmean(np.where(EV.mid10.notna(), cont, np.nan)[EV.filled.to_numpy()])), 3)
o["continued_frac_unfilled"] = round(float(np.nanmean(np.where(EV.mid10.notna(), cont, np.nan)[(~EV.filled & ok).to_numpy()])), 3)
# entry price of the bought side vs mid at detection: how much over the pre-jump mid we pay
bought = np.where(EV.dir > 0, EV.bk_det, 1 - EV.bb_det)
o["bought_px_median"] = round(float(np.median(bought)), 3)
# concurrency: positions open between fill (tdet+6 s) and exit (tdet+601 s) at 50 USD each
f = EV[EV.filled]
ev_t = sorted([(t + 6000, 1) for t in f.tdet_ms] + [(t + 601000, -1) for t in f.tdet_ms])
c = mx = 0
for _, d in ev_t:
    c += d; mx = max(mx, c)
o["max_concurrent"] = mx
cap = sorted([(t + 6000, s) for t, s in zip(f.tdet_ms, f.d5_b50_cost)] + [(t + 601000, -s) for t, s in zip(f.tdet_ms, f.d5_b50_cost)])
c = mxc = 0.0
for _, d in cap:
    c += d; mxc = max(mxc, c)
o["max_capital_usd"] = round(mxc, 0)
o["avg_cost_filled"] = round(float(f.d5_b50_cost.mean()), 2)
o["preseason_total"] = round(float(gt[gt.index.isin(set(G[G.preseason].game_key))].sum()), 0)
# the 20 USD exit cell, regular season, and the in-hour-only events
EV["net20"] = np.where(ok, EV.d5_b20_vexit - EV.d5_b20_cost - EV.d5_b20_fee - EV.d5_b20_xfee, 0.0)
o["total_exit_b20"] = round(float(EV.net20.sum()), 1)
json.dump(o, open(outp, "w"), indent=1, default=str)
print(json.dumps(o, indent=1, default=str))
