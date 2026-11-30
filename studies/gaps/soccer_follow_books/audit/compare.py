# usage: python3 -I compare.py <events.csv> <audit_dir> <out.csv>
import sys, glob, json, os, pandas as pd, numpy as np
EV, AD, OUT = sys.argv[1:4]
hrs = sorted(os.path.basename(f)[3:-4] for f in glob.glob(os.path.join(AD, 'ev_*.csv')) if os.path.getsize(f) > 5)
print('hours compared', len(hrs))
a = pd.read_csv(EV); a = a[a.tag.isin(hrs)].copy()
a['t0'] = (pd.to_datetime(a.t0_utc, utc=True).astype('datetime64[ms, UTC]').astype('int64'))
m = pd.concat([pd.read_csv(os.path.join(AD, f'ev_{h}.csv')) for h in hrs], ignore_index=True)
m = m[m.D == 5].copy()
m['dirn'] = np.where(m.dir == 'up', 1, -1)
j = a.merge(m, on=['slug', 't0'], how='outer', suffixes=('_a', '_m'), indicator=True)
print(j['_merge'].value_counts().to_dict())
both = j[j._merge == 'both'].copy()
cmp = {'dir': ('dir_a', 'dirn'), 'limit': ('c_lim', 'lim'), 'shares': ('b50_sh', 'sh'), 'cost': ('b50_cost', 'cost'), 'fee': ('b50_fee', 'fee'),
       'vexit': ('b50_vexit', 'vexit'), 'xfee': ('b50_xfee', 'xfee'), 'unabs': ('b50_unabs', 'unabs'), 'pnl': ('pnl_exit', 'pnl')}
both['dir_a'] = both['dir_x'] if 'dir_x' in both else both['dir_a']
for k, (x, y) in cmp.items():
    xa = both[x].fillna(0).astype(float); ya = both[y].fillna(0).astype(float)
    both['d_' + k] = (xa - ya).abs()
    print(k, 'max abs diff', round(float(both['d_' + k].max()), 6), 'n>1e-4:', int((both['d_' + k] > 1e-4).sum()))
print('author pnl (filled only) in these hours', round(float(a.pnl_exit.where(a.filled, 0).sum()), 4), 'audit pnl', round(float(m.pnl.sum()), 4))
print('only in author:', j[j._merge == 'left_only'][['slug', 't0_utc']].to_string())
print('only in audit:', j[j._merge == 'right_only'][['slug', 't0', 'dir_m' if 'dir_m' in j else 'dir', 'alive', 'resolved_at_q']].to_string())
print('lookahead (max recv used > t0+5000):', int((m.max_recv_used > m.t0 + 5000).sum()), 'not alive', int((~m.alive).sum()), 'resolved at q', int(m.resolved_at_q.sum()), 'chk', m.chk.value_counts(dropna=False).to_dict())
j.to_csv(OUT, index=False)
