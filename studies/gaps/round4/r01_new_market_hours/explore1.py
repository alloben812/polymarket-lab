import json,datetime as dt,collections,glob
import numpy as np,pandas as pd
R="/home/user/polymarket-lab/data/rewards_yield_map"
g=json.load(open(R+'/gamma.json')); c=json.load(open(R+'/candidates.json')); CIDS=sorted(c)
def ep(s):
    s=s.replace(' ','T')
    if s.endswith('+00'): s+=':00'
    return dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()
lo=dt.datetime(2026,11,26,tzinfo=dt.timezone.utc).timestamp(); hi=dt.datetime(2026,11,29,18,tzinfo=dt.timezone.utc).timestamp()
cr={}
for i,cid in enumerate(CIDS):
    x=g.get(cid)
    if x and x.get('createdAt'): cr[i]=ep(x['createdAt'])
md=pd.concat([pd.read_parquet(f) for f in sorted(glob.glob(R+'/build/md_2026-11-2[6-9].s*.parquet'))])
print(len(md), md.ci.nunique())
young=[i for i,t in cr.items() if lo<=t<hi]
print(len(young))
m=md[md.ci.isin(young)]
print(len(m),m.ci.nunique())
print(m.sort_values(['ci','date']).head(12))
# first day with a row
fd=m.groupby('ci').date.min(); 
cd=pd.Series({i:dt.datetime.fromtimestamp(cr[i],dt.timezone.utc).strftime('%Y-%m-%d') for i in young})
print(pd.crosstab(cd.loc[fd.index],fd))
