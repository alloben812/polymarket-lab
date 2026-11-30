"""Auditor's check of the secondary tables of results.md against events_all.csv (own code)."""
import json, numpy as np, pandas as pd
A="/home/user/polymarket-lab/studies/gaps/round1/r04_goal_settled_legs/"
e=pd.read_csv(A+'out/events_all.csv'); g=e[e.guard]
for lt,h in g.groupby('ltype'):
    wa=h[h.ask_q.notna()]
    print(lt,len(h),len(wa),wa.ask_q.median(),h.depth99_usd.median(),int((h.b50_c99_sh>0).sum()),round(h.b50_c99_net.sum(),2))
for k in (90,300,600):
    a=g['ask_%d'%k]; d=g['depth99_%d'%k]; b=g['bid_%d'%k]
    print('t+%d'%k,'with book',int(b.notna().sum()),'with ask',int(a.notna().sum()),'median ask',a.median(),'mean ask',round(a.mean(),3),'median depth',d.median(),'mean depth',round(d.mean(),2),'share<20',round((d[b.notna()]<20).mean()*100,1))
print('order: mean ask',round(g.ask_q.mean(),3),'mean depth',round(g.depth99_usd.mean(),2),'share<20',round((g.depth99_usd<20).mean()*100,1))
# D5 by processed-hour halves
gj=json.load(open('/home/user/polymarket-lab/data/r04_goal_settled_legs/events_work/groups.json'))['groups']
hrs=sorted(h for x in gj for h in x['hours']); ch=sorted(json.load(open('/home/user/polymarket-lab/data/soccer_follow_books/planned_hours.json'))['candidates'])
g=g.assign(tag=pd.to_datetime(g.t_b_ms,unit='ms').dt.strftime('%Y-%m-%dT%H'))
print('t_b hour not a fetched hour:', int((~g.tag.isin(hrs)).sum()))
