# Auditor's own D1/D2/D3, bootstrap, shares, INCONCLUSIVE conditions from the print table (price,size,side,mk24 only).
import json, numpy as np, pandas as pd, pyarrow.parquet as pq
D='/home/user/polymarket-lab/data/round4_r04_first_takers'; S='/tmp/claude-0/-home-user/05556429-066d-541b-b886-b8da26bcc648/scratchpad'
H=3600_000
st=json.load(open(f'{D}/stepA.json')); days=(st['WEND']-st['H0'])/H/24
o=pd.read_pickle(f'{S}/o.pkl'); b=pd.read_pickle(f'{S}/b.pkl')
p=pq.read_table(f'{D}/prints.parquet').to_pandas()
print('print cls counts',p.cls.value_counts().to_dict())
def deciding(p,b,label='',extra=None):
    q=p[p.cid.isin(b.index)].copy()
    q['cr']=b.cr.reindex(q.cid).values; q['ev']=b.ev2.reindex(q.cid).values
    q['age']=(q.t-q.cr)/H
    neg=(q.age<0).sum()
    q=q[(q.age>=0)&(q.age<6)]
    if extra is not None: q=q[extra(q)]
    q['notional']=q.price*q['size']
    q['v']=np.where(q.side=='buy',(q.mk24-q.price)*q['size'],(q.price-q.mk24)*q['size'])
    bu=q[q.side=='buy']; se=q[q.side=='sell']
    D1=bu.notional.sum()/days
    miss=q.loc[q.mk24.isna(),'notional'].sum()/q.notional.sum()
    D2=bu.v.sum()/bu.notional.sum(); D3=se.v.sum()/se.notional.sum()
    def boot(x):
        ag=x.groupby('ev').agg(v=('v','sum'),n=('notional','sum'))
        rng=np.random.default_rng(20261201); k=len(ag); r=[]
        V=ag.v.values; N=ag.n.values
        for _ in range(2000):
            i=rng.integers(0,k,k); r.append(V[i].sum()/N[i].sum())
        return np.percentile(r,5),np.percentile(r,95)
    es=bu.groupby('ev').notional.sum().sort_values(ascending=False)
    day=bu.groupby(pd.to_datetime(bu.t,unit='ms').dt.date).notional.sum()
    out=dict(label=label,n_buy=len(bu),n_sell=len(se),buy_usd=bu.notional.sum(),sell_usd=se.notional.sum(),D1=D1,D2=D2,D2b=boot(bu),D3=D3,D3b=boot(se),
        miss24=miss,top1=es.iloc[0]/es.sum(),top3=es.iloc[:3].sum()/es.sum(),top10=es.iloc[:10].sum()/es.sum(),ev_buy=len(es),
        topday=day.max()/day.sum(),neg_age=int(neg),mk_src=q.groupby('src24').notional.sum().div(q.notional.sum()).round(4).to_dict(),
        n_mk=q.cid.nunique(), usd_vs_exec=float((q.usd-q.notional).abs().max()))
    return out,q
r,q=deciding(p,b,'deciding')
for k,v in r.items(): print(k,v)
print('events with birth',b.ev2.nunique())
# side/value convention used by executor matches?
print('max |val24 - own v|', float((q.val24-q.v).abs().max()))
# mark before trade check: mk24 must be time t+24h; settled marks: settlement must be <= t+24h
q.to_pickle(f'{S}/q.pkl')
