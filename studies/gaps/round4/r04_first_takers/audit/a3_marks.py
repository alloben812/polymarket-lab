# Auditor's check of +24h marks: book marks against the minute midpoint series, settled marks against gamma closedTime and
# the last pre-close midpoint; timing (no mark before the trade); prints vs the earlier exchange-sweep market-hour trade counts.
import glob, json, hashlib, numpy as np, pandas as pd, pyarrow.parquet as pq, pyarrow.dataset as ds
D='/home/user/polymarket-lab/data/round4_r04_first_takers'; S='/tmp/claude-0/-home-user/05556429-066d-541b-b886-b8da26bcc648/scratchpad'
H=3600_000
q=pd.read_pickle(f'{S}/q.pkl'); o=pd.read_pickle(f'{S}/o.pkl')
cids=set(q.cid)
mids=[]
for f in sorted(glob.glob(f'{D}/hours/*.mid.parquet')):
    t=pq.read_table(f,columns=['cid','t','adj','pbb','pbk']).to_pandas(); mids.append(t[t.cid.isin(cids)])
m=pd.concat(mids).sort_values(['cid','t']); del mids
print('mid rows',len(m), 'markets',m.cid.nunique())
g=dict(tuple(m.groupby('cid')))
def adj_at(cid,tq,tmin=None):
    x=g.get(cid)
    if x is None: return np.nan,np.nan
    x=x[x.t<=tq]
    if tmin is not None: x=x[x.t>=tmin]
    if len(x)==0: return np.nan,np.nan
    return x.adj.iloc[-1], x.t.iloc[-1]
# 1) book marks: all book-marked deciding prints
bk=q[q.src24=='book']
res=[]
for r in bk.itertuples():
    a,ta=adj_at(r.cid,r.t+24*H)
    if a==a and r.flip: a=1-a
    res.append((a,ta))
bk=bk.assign(my=[x[0] for x in res],myt=[x[1] for x in res])
d=(bk.my-bk.mk24).abs()
print('BOOK marks: n',len(bk),'my mark nan',int(bk.my.isna().sum()),'|diff|>0.001',int((d>0.001).sum()),'USD share mismatched',
      round(bk.loc[d>0.001,'notional'].sum()/bk.notional.sum(),4))
print('book mark point time before the print (look-ahead reversed):',int((bk.myt<bk.t).sum()), ' mark point after t+24h:',int((bk.myt>bk.t+24*H).sum()))
# 2) settled marks: closedTime from gamma must be <= t+24h; value vs gamma outcome via last pre-close midpoint of stored token
se=q[q.src24=='settled'].copy()
se['clo']=o.clo.reindex(se.cid).values; se['win']=o.win.reindex(se.cid).values
print('SETTLED: n',len(se),'USD',round(se.notional.sum()),' gamma closedTime missing',int(se.clo.isna().sum()),
      ' closedTime > t+24h:',int((se.clo>se.t+24*H).sum()),'USD',round(se.loc[se.clo>se.t+24*H,'notional'].sum()))
print('settled mk24 values',se.mk24.value_counts().to_dict())
# implied stored-token outcome from midpoint just before close
agree=dis=unk=0; dis_usd=0
for cid,x in se.groupby('cid'):
    a,_=adj_at(cid,x.clo.iloc[0] if x.clo.iloc[0]==x.clo.iloc[0] else x.t.max()+24*H)
    if a!=a or 0.1<a<0.9: unk+=len(x); continue
    sw=1.0 if a>=0.9 else 0.0
    exp=np.where(x.flip,1-sw,sw)
    ok=(exp==x.mk24.values)
    agree+=ok.sum(); dis+=(~ok).sum(); dis_usd+=x.notional.values[~ok].sum()
print('settled value vs pre-close midpoint: agree',agree,'disagree',dis,'(USD',round(dis_usd),') undetermined',unk)
# 3) last_valid / last_print are disclosed; check last_valid mark point is after the print
lv=q[q.src24=='last_valid']
bad=0
for r in lv.itertuples():
    x=g.get(r.cid)
    if x is None: continue
    x=x[(x.t<=r.t+24*H)&(x.adj==x.adj)]
    if len(x) and x.t.iloc[-1]<r.t-60_000: bad+=1
print('LAST_VALID n',len(lv),' whose last defined adj is before the print (mark before trade):',bad)
q[['cid','t','src24','notional']].to_pickle(f'{S}/q2.pkl')
# 4) completeness of prints: hash-selected 150 deciding markets with a first trade -> compare print counts per clock hour
#    (age 0..6h hours fully covered) with the exchange-sweep mk tables (ntr = trade count per market-hour, recorded earlier).
p=pq.read_table(f'{D}/prints.parquet',columns=['cid','t','usd']).to_pandas()
b=pd.read_pickle(f'{S}/b.pkl')
allm=sorted(set(b.index))
samp=sorted(allm,key=lambda c: hashlib.sha256(('r404audit'+c).encode()).hexdigest())[:300]
ps=p[p.cid.isin(samp)].copy(); ps['hr']=pd.to_datetime(ps.t,unit='ms').dt.strftime('%Y-%m-%dT%H')
cr=b.cr.reindex(samp)
cat=o.cat.reindex(samp)
rows=[]
for c in samp:
    h0=int(np.ceil(cr[c]/H))  # first full clock hour after creation
    for h in range(h0,h0+5):   # hours fully within age 0-6h
        tag=pd.Timestamp(h*H,unit='ms').strftime('%Y-%m-%dT%H')
        f=f'/home/user/polymarket-lab/data/exchange_sweep_books/hours/{tag}.{cat[c]}.mk.parquet'
        rows.append((c,tag,f))
cmp=[]
from collections import defaultdict
byf=defaultdict(list)
for c,tag,f in rows: byf[f].append((c,tag))
for f,lst in byf.items():
    try: t=pq.read_table(f,columns=['cid','ntr','usd']).to_pandas().groupby('cid').sum()
    except Exception as e: t=None
    for c,tag in lst:
        mine=ps[(ps.cid==c)&(ps.hr==tag)]
        sw=(t.loc[c,'ntr'],t.loc[c,'usd']) if (t is not None and c in t.index) else (0,0.0) if t is not None else (np.nan,np.nan)
        cmp.append((c,tag,len(mine),mine.usd.sum(),sw[0],sw[1]))
cmp=pd.DataFrame(cmp,columns=['cid','hr','n_exec','usd_exec','n_sweep','usd_sweep'])
cmp=cmp.dropna()
print('COMPLETENESS sample: market-hours',len(cmp),'markets',cmp.cid.nunique(),' exec prints',cmp.n_exec.sum(),' sweep trades',cmp.n_sweep.sum(),
      ' exec USD',round(cmp.usd_exec.sum()),' sweep USD',round(cmp.usd_sweep.sum()))
print(' market-hours exact count match',int((cmp.n_exec==cmp.n_sweep).sum()),' exec<sweep',int((cmp.n_exec<cmp.n_sweep).sum()),' exec>sweep',int((cmp.n_exec>cmp.n_sweep).sum()))
cmp.to_csv('/home/user/polymarket-lab/studies/gaps/round4/r04_first_takers/audit/completeness_sample.csv',index=False)
