# Settled marks: value vs last plain midpoint of the stored token before gamma closedTime (any distance), and vs gamma outcome column.
import glob, numpy as np, pandas as pd, pyarrow.parquet as pq
D='/home/user/polymarket-lab/data/round4_r04_first_takers'; S='/tmp/claude-0/-home-user/05556429-066d-541b-b886-b8da26bcc648/scratchpad'
H=3600_000
q=pd.read_pickle(f'{S}/q.pkl'); o=pd.read_pickle(f'{S}/o.pkl')
se=q[q.src24=='settled'].copy(); cids=set(se.cid)
m=pd.concat([pq.read_table(f,columns=['cid','t','adj','pbb','pbk']).to_pandas().query('cid in @cids') for f in sorted(glob.glob(f'{D}/hours/*.mid.parquet'))])
m['pm']=(m.pbb+m.pbk)/2
m=m.sort_values('t')
se['clo']=o.clo.reindex(se.cid).values
print('hours from print to close: median',np.median((se.clo-se.t)/H),' max',((se.clo-se.t)/H).max())
lastm=m.dropna(subset=['pm']).groupby('cid').agg(tl=('t','last'),lpm=('pm','last'))
se=se.join(lastm,on='cid')
print('markets',se.cid.nunique(),' last plain mid available',se.lpm.notna().mean().round(3),' hours last mid before close median',np.nanmedian((se.clo-se.tl)/H))
sw=np.where(se.lpm>=0.5,1.0,0.0); exp=np.where(se.flip,1-sw,sw)
okm=se.lpm.notna()&((se.lpm<=0.2)|(se.lpm>=0.8))
print('decisive last mid (<=0.2 or >=0.8):',int(okm.sum()),' agree',int(((exp==se.mk24)&okm).sum()),' disagree',int(((exp!=se.mk24)&okm).sum()),
      ' disagree USD',round(se.loc[(exp!=se.mk24)&okm,'notional'].sum()))
print('mk24 == mk_out (gamma outcome) where mk_out known:',int((se.mk24==se.mk_out).sum()),'of',int(se.mk_out.notna().sum()))
# by token price sanity: buyers at >0.9 in settled markets: share resolving 1
x=se[(se.side=='buy')]
print('settled buys: price>0.9 resolve 1 share',round((x[x.price>0.9].mk24==1).mean(),3),' price<0.1 resolve 1 share',round((x[x.price<0.1].mk24==1).mean(),3))
