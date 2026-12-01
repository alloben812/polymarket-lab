# R4-05 audit: secondary checks on top of a1 (own entries in a1_entries.parquet). No executor code imported.
import json, glob, os, re
import numpy as np, pandas as pd, pyarrow.parquet as pq
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '../../../../..'))
D = os.path.join(ROOT, 'data/round4_r05_birth_favourite'); H = os.path.join(D, 'hours_final')
X = os.path.join(ROOT, 'studies/gaps/round4/r05_birth_favourite/out')
E = pd.read_parquet(os.path.join(HERE, 'a1_entries.parquet'))
d = E[E.deciding_mkt & (E.status == 'entry')].copy(); d['res'] = d.net - d.cost
d['day'] = pd.to_datetime(d.created, unit='ms', utc=True).dt.strftime('%Y-%m-%d')
def ret(x): return x.res.sum() / x.cost.sum()
out = {}
# (a) overlap with R4-04's births
r4 = pd.read_parquet(os.path.join(ROOT, 'data/round4_r04_first_takers/markets.parquet'))
bcol = 'birth' if 'birth' in r4.columns else None
r4b = set(r4.loc[r4[bcol].astype(bool), 'cid']) if bcol else set()
out['r04_births_in_deciding'] = int(d.cid.isin(r4b).sum())
out['r04_rows_in_deciding'] = int(d.cid.isin(set(r4.cid)).sum())
out['min_created'] = str(pd.to_datetime(d.created.min(), unit='ms', utc=True))
# (b) splits vs executor table1
t1 = pd.read_csv(os.path.join(X, 'table1_splits.csv'))
own = []
for col, key in [('cls', 'cls'), ('cat', 'cat'), ('day', 'created_day')]:
    for v, g in d.groupby(col): own.append((key, str(v), len(g), round(ret(g), 4)))
d['pb'] = np.where(d.price < 0.80 - 1e-9, '0.70-0.80', '0.80-0.90'); d['ab'] = np.where(d.age_h < 1, '0-1 h', '1-6 h')
for col, key in [('pb', 'price_band'), ('ab', 'age_band')]:
    for v, g in d.groupby(col): own.append((key, v, len(g), round(ret(g), 4)))
own = pd.DataFrame(own, columns=['split', 'value', 'n_own', 'ret_own'])
print(t1.columns.tolist())
m = own.merge(t1, on=['split', 'value'], how='outer')
print(m.iloc[:, :8].to_string())
# (c) family share
fam = d.ev_slug.fillna(d.slug).str.lower()
fam = fam.str.replace(r'\d+', '', regex=True).str.replace(r'\b(january|february|march|april|may|june|july|august|september|october|november|december|am|pm|et)\b', '', regex=True)
fam = fam.str.replace(r'-+', '-', regex=True).str.strip('-')
d['fam'] = fam
pos = d[d.res > 0]
fs = pos.groupby('fam').res.sum().sort_values(ascending=False) / pos.res.sum()
out['n_families_own'] = int(d.fam.nunique()); out['top_family'] = fs.index[0]; out['top_family_share'] = float(fs.iloc[0])
# (d) strict reading gap: markets with an in-band trigger that is not the first buy of its token
out['triggers_not_first_buy'] = int((E.deciding_mkt & ~E.first_buy).sum())
out['RET_strict_subset'] = float(ret(d[d.first_buy])); out['N_strict_subset'] = int(d.first_buy.sum())
# (e) side consistency subset
c = d[d.consistent.astype(float) == 1.0]
out['RET_consistent'] = float(ret(c)); out['N_consistent'] = int(len(c))
# (f) exit snapshots: finalized flag, last update
sn = pd.concat([pq.read_table(f).to_pandas() for f in sorted(glob.glob(H + '/*.snap.parquet'))])
sn = sn[(sn.kind == 'F') & (sn.delay_ms == 60000)]
ex = sn[sn.phase == 1].set_index('cid'); en = sn[sn.phase == 0].set_index('cid')
dd = d[d.exit_src == 'bids']
out['exit_finalized'] = int(ex.loc[dd.cid, 'finalized'].sum())
out['exit_lastupd_after_due'] = int((ex.loc[dd.cid, 'last_upd'] > ex.loc[dd.cid, 'due']).sum())
out['entry_lasttrade_after_due'] = int((en.loc[d.cid, 'last_trade'] > en.loc[d.cid, 'due']).sum())
out['entry_snap_dupes'] = int(en.index.duplicated().sum()); out['exit_snap_dupes'] = int(ex.index.duplicated().sum())
# (g) exits after 29T19 hole: nm_hour of those markets
mk = pd.read_parquet(os.path.join(D, 'markets.parquet'), columns=['cid', 'nm_hour']).drop_duplicates('cid').set_index('cid')
hole = pd.Timestamp('2026-11-29T19:00Z').value // 10**6
late = d[(d.trig_t + 60000 + 24 * 3.6e6) >= hole]
out['entries_exit_after_29T19'] = int(len(late)); out['their_min_nm_hour'] = str(mk.loc[late.cid, 'nm_hour'].min()) if len(late) else None
# (h) without top event / top day
te = d.groupby('ev').cost.sum().sort_values(ascending=False).index[:3]
out['RET_wo_top3_events_by_cost'] = float(ret(d[~d.ev.isin(te)]))
out['RET_by_day'] = {k: round(float(ret(g)), 4) for k, g in d.groupby('day')}
# (i) entry price vs trigger price, cap
out['mean_entry_px'] = float((d.notional / d.shares).mean()); out['max_entry_px_avg'] = float((d.notional / d.shares).max())
out['n_full_fill'] = int((d.notional >= 20 - 1e-6).sum())
# (j) executor's entries_F.csv agreement per entry
ef = pd.read_csv(os.path.join(X, 'entries_F.csv'))
ef = ef[ef.deciding == True]
j = d.merge(ef, on='cid', suffixes=('', '_x'))
for a, b in [('cost', 'cost_x'), ('net', 'net_bids')]:
    if b in j.columns: out['maxdiff_' + a] = float((j[a] - j[b]).abs().max())
out['joined'] = int(len(j))
# (k) gamma request spacing
ts = []
for ln in open(os.path.join(D, 'gamma_requests.log')):
    if ' GET ' in ln: ts.append(pd.Timestamp(ln.split()[0]))
ts = pd.Series(ts).sort_values(); dt = ts.diff().dt.total_seconds().dropna()
out['gamma_requests'] = int(len(ts)); out['gamma_min_gap_s'] = float(dt.min()); out['gamma_gaps_under_2s'] = int((dt < 2).sum())
# (l) per-file RSS from done.json (main and repair passes)
mx = []
for f in glob.glob(os.path.join(D, 'hours', '*.done.json')) + glob.glob(os.path.join(D, 'hours_fix', '*.done.json')):
    j_ = json.load(open(f))
    for fl in j_.get('files', []): mx.append((fl.get('rss_mb', 0), j_['tag'], fl['cat'], os.path.basename(os.path.dirname(f))))
mx.sort(reverse=True); out['done_json_rss_top5'] = mx[:5]
print(json.dumps(out, indent=1, default=str))
json.dump(out, open(os.path.join(HERE, 'a2_checks.json'), 'w'), indent=1, default=str)
