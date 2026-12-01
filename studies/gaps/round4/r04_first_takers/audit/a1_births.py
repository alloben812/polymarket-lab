# Auditor's own recomputation of births and classes from raw gamma records + candidate list + first-record times.
import json, glob, numpy as np, pandas as pd, pyarrow.parquet as pq
D='/home/user/polymarket-lab/data/round4_r04_first_takers'
H=3600_000
st=json.load(open(f'{D}/stepA.json')); H0=st['H0']; WEND=st['WEND']
def ms(s):
    if not s: return np.nan
    return pd.Timestamp(s).value/1e6 if pd.Timestamp(s).tzinfo else pd.Timestamp(s,tz='UTC').value/1e6
rows=[]
for line in open(f'{D}/gamma_births.jsonl'):
    r=json.loads(line)
    op=r.get('outcomePrices'); op=json.loads(op) if op else None
    win=None
    if r.get('closed') and op and sorted(op)==['0','1']: win=op.index('1')
    rows.append(dict(cid=r['cid'],cr=ms(r.get('createdAt')),end=ms(r.get('endDate')),clo=ms(r.get('closedTime')),
        closed=bool(r.get('closed')),win=win,ev=r.get('event_id'),evslug=r.get('event_slug'),
        tok=json.loads(r['clobTokenIds'])[0] if r.get('clobTokenIds') else None))
g=pd.DataFrame(rows).drop_duplicates('cid',keep='last').set_index('cid')
c=pq.read_table(f'{D}/cands.parquet').to_pandas().drop_duplicates('cid').set_index('cid')
fs=pd.concat([pq.read_table(f).to_pandas() for f in sorted(glob.glob(f'{D}/hours/*.fs.parquet'))]).groupby('cid')['t_first'].min()
print('klass counts', c.klass.value_counts().to_dict())
o=c[c.klass=='other'].join(g,how='left').join(fs.rename('tf'),how='left')
o['life_clo']=(np.where(o.clo>0,o.clo,o.end)-o.cr)/H
o['life_end']=(o.end-o.cr)/H
inwin=(o.cr>=H0)&(o.cr<WEND)
dt=(o.tf-o.cr)/1000
birth=inwin&(dt>=-300)&(dt<=3600)
o['birth']=birth
crypto=o.cat.str.startswith('crypto')
o['sc_clo']=crypto&(o.life_clo<24)
o['sc_end']=crypto&(o.life_end<24)
o['ev2']=o.ev.fillna(pd.Series(o.index,index=o.index))
o['ch']=np.floor(o.cr/H)
grp=o[o.cr==o.cr].groupby(['ev2','ch']).size()
o['gn']=[grp.get((e,h),0) for e,h in zip(o.ev2,o.ch)]
b=o[o.birth & ~o.sc_clo].copy()
b['cls']=np.where(b.gn>=3,'L','S')
print('births other klass',int(birth.sum()),'short-crypto(closedTime life) among births',int((o.birth&o.sc_clo).sum()),
      'short-crypto(endDate life)', int((o.birth&o.sc_end).sum()))
print('births deciding',len(b),b.cls.value_counts().to_dict(),'events',b.ev2.nunique())
print('births sc by closedTime but NOT by endDate:',int((o.birth&o.sc_clo&~o.sc_end).sum()))
print('births sc by endDate but not closedTime:',int((o.birth&~o.sc_clo&o.sc_end).sum()))
m=pq.read_table(f'{D}/markets.parquet',columns=['cid','cls','birth','ev_key']).to_pandas().set_index('cid')
mm=m[m.birth & m.cls.isin(['L','S'])]
print('executor deciding births',len(mm),mm.cls.value_counts().to_dict())
j=b[['cls']].join(mm[['cls']],rsuffix='_x',how='outer')
print('cls agreement:\n',pd.crosstab(j.cls.fillna('none'),j.cls_x.fillna('none')))
o[['birth','sc_clo','sc_end','life_clo','life_end','cr','clo','end','win','ev2','evslug','cat','tok']].to_pickle('/tmp/claude-0/-home-user/05556429-066d-541b-b886-b8da26bcc648/scratchpad/o.pkl')
b[['cls','ev2','cr']].to_pickle('/tmp/claude-0/-home-user/05556429-066d-541b-b886-b8da26bcc648/scratchpad/b.pkl')
