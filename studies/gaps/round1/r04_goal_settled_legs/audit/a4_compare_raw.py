"""Compare the auditor's raw-hour replay (a3) with the executor's events_all.csv. usage: a4_compare_raw.py <out_raw_csv> <g0_ms>"""
import sys, pandas as pd, numpy as np
A="/home/user/polymarket-lab/studies/gaps/round1/r04_goal_settled_legs/"
r=pd.read_csv(A+'audit/'+sys.argv[1]); g0=int(sys.argv[2]); e=pd.read_csv(A+'out/events_all.csv')
ev=r[r.status=='event']; ex=e[e.t_b_ms.between(g0,g0+3600000-1)]
print('events raw',len(ev),'exec (t_b in hour)',len(ex),'common',len(set(ev.m)&set(ex.m)))
j=ev.merge(e,on='m',suffixes=('_raw','_x'))
print('t_b equal',int((j.t_b_raw==j.t_b_ms).sum()),len(j))
g=j[j.guard_x==True]
for c1,c2 in [('bid_guard','bid_at_guard'),('bid_q_raw','bid_q_x'),('ask_q_raw','ask_q_x'),('depth99','depth99_usd'),('net50','b50_c99_net')]:
    x=g[c1].astype(float); y=g[c2].astype(float); eq=((x-y).abs()<1e-6*np.maximum(1,y.abs()))|(x.isna()&y.isna())
    print(c1,int(eq.sum()),'/',len(g))
print('recorded ask (raw best_bid_ask) vs executor rec_ask', int(((g.rec_ask_raw.astype(float)-g.rec_ask_x.astype(float)).abs()<1e-9).sum()),'/',len(g))
f=g[g.sh50>0]; print(f[['slug_raw','bid_q_raw','ask_q_raw','rec_bid_raw','rec_ask_raw','depth99','net50']].to_string())
