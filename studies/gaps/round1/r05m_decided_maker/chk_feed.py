"""Independent check of the crossing finding using only the feed's own best_bid / best_ask fields (no book replay)."""
import json, os, numpy as np, pandas as pd, pyarrow.parquet as pq
ROOT=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../..")); EXT=ROOT+"/data/rewards_yield_map/ext"
m=pd.read_csv(ROOT+"/data/r05m_decided_maker/minutes.csv"); m=m[m.tag=="T60"]
cis=sorted(m.ci.unique())
tags=[f"2026-11-{d}T{h:02d}" for d in ("27","28","29","30") for h in range(24) if os.path.exists(f"{EXT}/2026-11-{d}T{h:02d}.done.json")]
frames=[]
for t in tags:
    for j in range(3):
        e=pq.read_table(f"{EXT}/{t}.ev.s{j}.parquet",filters=[("ci","in",[int(c) for c in cis]),("et","in",[0,3])],columns=["ci","rts","isno","best_bid","best_ask"]).to_pandas()
        frames.append(e)
E=pd.concat(frames)
E["bb"]=np.where(E.isno,1000-np.rint(E.best_ask*1000),np.rint(E.best_bid*1000)); E["ba"]=np.where(E.isno,1000-np.rint(E.best_bid*1000),np.rint(E.best_ask*1000))
E=E.sort_values(["ci","rts"])
res=[]
for ci,g in m.groupby("ci"):
    e=E[E.ci==ci]; ts=e.rts.values; 
    j=np.searchsorted(ts,g.tq.values,side="right")-1
    ok=j>=0
    fb=np.where(ok,e.bb.values[np.clip(j,0,None)],np.nan); fa=np.where(ok,e.ba.values[np.clip(j,0,None)],np.nan)
    lab=g.label_yes.values; qb=g.qb.values; qa=g.qa.values
    cb=np.where(lab==0,fa<=qb,False); ca=np.where(lab==1,fb>=qa,False)
    res.append(pd.DataFrame({"ci":ci,"lab":lab,"feed_cross_b":cb,"feed_cross_a":ca,"my_cross_b":g.cross_b.values,"my_cross_a":g.cross_a.values,"ok":ok}))
R=pd.concat(res)
print("minutes",len(R),"with a feed row",int(R.ok.sum()))
print("dead: feed says bid crosses",R[R.lab==0].feed_cross_b.mean(),"replay says",R[R.lab==0].my_cross_b.mean())
print("certain: feed says ask crosses",R[R.lab==1].feed_cross_a.mean(),"replay says",R[R.lab==1].my_cross_a.mean())
print("agreement b",(R.feed_cross_b==R.my_cross_b.astype(bool)).mean(),"a",(R.feed_cross_a==R.my_cross_a.astype(bool)).mean())
