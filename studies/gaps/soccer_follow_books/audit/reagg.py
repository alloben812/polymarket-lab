# Audit re-aggregation of out/events.csv (own code). usage: python3 -I reagg.py <events.csv> <markets.parquet> <ev_dir> <out.json>
import sys, json, glob, os, numpy as np, pandas as pd
EV, MK, EVD, OUT = sys.argv[1:5]
e = pd.read_csv(EV); mk = pd.read_parquet(MK)
proc = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(EVD, '*.json')))
ph = pd.to_datetime(pd.Series(proc), format='%Y-%m-%dT%H', utc=True)
res = {}
for fam in ['soccer-top-ml', 'soccer-other-ml', 'pooled']:
    fm = mk if fam == 'pooled' else mk[mk.fam == fam]
    fm = fm[fm.oos]
    ms_ = fm.groupby('event')['start'].min()
    # processed match: in-play window [start, start+135 min] overlaps a processed hour [h, h+1h)
    pm = [ev for ev, st in ms_.items() if ((ph < st + pd.Timedelta(minutes=135)) & (ph + pd.Timedelta(hours=1) > st)).any()]
    x = e[(~e.in_sample) & ((e.fam == fam) | (fam == 'pooled'))].copy()
    x['pnl'] = x['pnl_exit'].where(x['filled'], 0.0)
    extra = sorted(set(x.event) - set(pm))
    pm = sorted(set(pm) | set(x.event), key=lambda v: (ms_.get(v, pd.Timestamp.max.tz_localize('UTC')), v))
    per = x.groupby('event')['pnl'].sum().reindex(pm).fillna(0.0)
    tot = float(per.sum())
    rng = np.random.default_rng(12345)
    v = per.to_numpy(); b = np.array([v[rng.integers(0, len(v), len(v))].sum() for _ in range(2000)])
    ve = x.groupby('event')['pnl'].sum().to_numpy(); be = np.array([ve[rng.integers(0, len(ve), len(ve))].sum() for _ in range(2000)])
    half = set(pm[:(len(pm) + 1) // 2])
    h1 = float(per[per.index.isin(half)].sum()); h2 = tot - h1
    srt = per.sort_values(ascending=False)
    filled = x[x.filled]
    r = dict(events=len(x), filled=int(x.filled.sum()), filled_matches=int(filled.event.nunique()), processed_matches=len(pm),
             matches_not_in_window_but_with_events=len(extra), total=round(tot, 2), usd_week=round(tot * 1218 / len(proc) / 13.506, 1),
             ci_all_matches=[round(float(np.percentile(b, 2.5)), 2), round(float(np.percentile(b, 97.5)), 2)],
             ci_event_matches_only=[round(float(np.percentile(be, 2.5)), 2), round(float(np.percentile(be, 97.5)), 2)],
             half1=round(h1, 2), half2=round(h2, 2), top_match=srt.index[0], top_match_usd=round(float(srt.iloc[0]), 2),
             top_match_share_of_total=(round(float(srt.iloc[0]) / tot, 3) if tot > 0 else None),
             without_top3=round(float(srt.iloc[3:].sum()), 2), best_fill=round(float(filled.pnl.max()), 2),
             without_best_fill=round(tot - float(filled.pnl.max()), 2),
             fill_rate=round(float(x.filled.mean()), 4),
             assumed_full_fill_total=round(float(x.pnl_assumed_full_fill_exit.sum()), 2),
             unfilled_assumed_per_event=round(float(x[~x.filled].pnl_assumed_full_fill_exit.mean()), 3),
             filled_assumed_per_event=round(float(filled.pnl_assumed_full_fill_exit.mean()), 3),
             filled_actual_per_event=round(float(filled.pnl.mean()), 3),
             chk_ok_rate=round(float(x.chk_ok.mean()), 4),
             entry_le_050=round(float(filled[filled.entry_px <= 0.5].pnl.sum()), 2), entry_gt_050=round(float(filled[filled.entry_px > 0.5].pnl.sum()), 2),
             cost_per_fill=round(float(filled.b50_cost.mean()), 2), fees_entry=round(float(filled.b50_fee.sum()), 2), fees_exit=round(float(filled.b50_xfee.sum()), 2),
             pnl_before_fees=round(float((filled.b50_vexit - filled.b50_cost).sum()), 2),
             hold_value_pnl=round(float((np.where(filled.dir > 0, filled.hold0, 1 - filled.hold0) * filled.b50_sh - filled.b50_cost - filled.b50_fee).sum()), 2),
             )
    a = r['filled'] >= 150 and r['filled_matches'] >= 40
    r['cond'] = dict(a=a, b=tot > 0 and r['ci_all_matches'][0] > 0, c=h1 > 0 and h2 > 0, d=tot > 0 and srt.iloc[0] <= 0.25 * tot, e=r['without_top3'] > 0)
    r['decision'] = 'PASS' if all(r['cond'].values()) else ('FAIL' if a and tot <= 0 else 'INCONCLUSIVE')
    res[fam] = r
# in-sample leak check
ins_ev = set(mk[mk.in_sample].event); oos_rows = e[~e.in_sample]
res['leak'] = dict(oos_rows_with_insample_event=int(oos_rows.event.isin(ins_ev).sum()),
                   oos_rows_fam_mismatch=int((oos_rows.merge(mk[['slug', 'fam', 'oos']], on='slug', how='left').pipe(lambda d: (d.fam_x != d.fam_y) | (~d.oos.astype(bool)))).sum()))
json.dump(res, open(OUT, 'w'), indent=1, default=str)
print(json.dumps(res, indent=1, default=str))
