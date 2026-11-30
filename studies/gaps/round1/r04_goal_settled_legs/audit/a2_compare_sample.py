"""Compare the auditor's replay of the sample hours with the executor's events_all.csv."""
import pandas as pd, numpy as np
A="/home/user/polymarket-lab/studies/gaps/round1/r04_goal_settled_legs/"
import sys
fn = sys.argv[1] if len(sys.argv) > 1 else 'out_sample_events.csv'
a=pd.read_csv(A+'audit/'+fn); e=pd.read_csv(A+'out/events_all.csv')
ev=a[a.status=='event']
j=ev.merge(e,on='m',suffixes=('_a','_x'))
print('events', len(j), 'guard pass mine', int(ev.guard.sum()), 'exec', int(j.guard_x.sum()))
for c1,c2 in [('t_b_a','t_b_ms'),('bid_guard','bid_at_guard'),('bid_q_a','bid_q_x'),('ask_q_a','ask_q_x'),('depth99','depth99_usd'),('b50_c0.99_sh','b50_c99_sh'),('b50_c0.99_net','b50_c99_net'),('b500_c0.99_net','b500_c99_net'),('b500_c0.995_net','b500_c995_net'),('n_rows_pm30','n_rows_q_pm30')]:
    x=j[c1].astype(float).fillna(-1); y=j[c2].astype(float).fillna(-1)
    eq=(np.abs(x-y)<=1e-4*np.maximum(1,np.abs(y)))
    print(f'{c1:16s} equal {int(eq.sum())}/{len(j)} maxdiff {float(np.abs(x-y).max()):.6g}')
    if (~eq).any(): print(j.loc[~eq,['slug_a',c1,c2]].head(5).to_string())
g=j[j.guard_a]
print('sample guard-passing', len(g), 'with ask', int(g.ask_q_a.notna().sum()), 'median ask', g.ask_q_a.median(), 'median depth', g.depth99.median(), 'fills', int((g['b50_c0.99_sh']>0).sum()), 'net', g['b50_c0.99_net'].sum())
print('result0 vs listing exec', int((j.result0_a==j.result0_x).sum()), len(j))
