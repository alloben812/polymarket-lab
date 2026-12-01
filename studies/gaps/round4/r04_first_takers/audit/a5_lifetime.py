# Sensitivity of the short-crypto lifetime rule: closedTime (realised, outcome-dependent) vs endDate (scheduled).
import json, numpy as np, pandas as pd, pyarrow.parquet as pq
D='/home/user/polymarket-lab/data/round4_r04_first_takers'; S='/tmp/claude-0/-home-user/05556429-066d-541b-b886-b8da26bcc648/scratchpad'
H=3600_000; days=(json.load(open(f'{D}/stepA.json'))['WEND']-json.load(open(f'{D}/stepA.json'))['H0'])/H/24
q=pd.read_pickle(f'{S}/q.pkl'); o=pd.read_pickle(f'{S}/o.pkl')
only_end=set(o.index[o.birth&~o.sc_clo&o.sc_end]); only_clo=o[o.birth&o.sc_clo&~o.sc_end]
def stat(x):
    bu=x[x.side=='buy']; ag=bu.groupby('ev').agg(v=('v','sum'),n=('notional','sum'))
    rng=np.random.default_rng(20261201); V=ag.v.values; N=ag.n.values; k=len(ag)
    r=[V[i].sum()/N[i].sum() for i in (rng.integers(0,k,k) for _ in range(2000))]
    return round(bu.v.sum()/bu.notional.sum(),4),round(np.percentile(r,5),4),round(np.percentile(r,95),4),round(bu.notional.sum())
print('deciding',stat(q))
x=q[q.cid.isin(only_end)]
print('155 markets short by endDate only: first-trade buy USD',round(x[x.side=='buy'].notional.sum()),' their D2',round(x[x.side=='buy'].v.sum()/max(x[x.side=='buy'].notional.sum(),1e-9),4))
print('drop them (endDate rule):',stat(q[~q.cid.isin(only_end)]))
print('25 markets short by closedTime only (excluded, outcome-dependent): win counts',only_clo.win.value_counts(dropna=False).to_dict(),
      ' median hours closed before endDate',round(float(np.median((only_clo.end-only_clo.clo)/H)),2))
print(only_clo.evslug.value_counts().head(8).to_dict())
# their notional at age 0-6h from the earlier sweep mk tables (size bound only)
tot=0.0
for c,r in only_clo.iterrows():
    for h in range(int(r.cr//H), int(r.cr//H)+7):
        tag=pd.Timestamp(h*H,unit='ms').strftime('%Y-%m-%dT%H')
        try:
            t=pq.read_table(f'/home/user/polymarket-lab/data/exchange_sweep_books/hours/{tag}.{r.cat}.mk.parquet',columns=['cid','usd']).to_pandas()
            tot+=t.loc[t.cid==c,'usd'].sum()
        except Exception: pass
print('25 excluded markets: notional (all sides) in clock hours of age ~0-7h from sweep tables:',round(tot))
