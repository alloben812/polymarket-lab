"""Audit diagnostic (post-hoc, ONE added variant family, labelled): outcome-blind 'follow the first jump' order.
Trigger: first print in [te-30min, te+30min] whose implied Yes price differs from the last pre-te-30min Yes price by >=0.10
(either direction; threshold capped so that a move to >=0.95/<=0.05 counts). Direction = side that rose. No knowledge of the winner
is used until settlement. Buy that side from start=trigger_match_time+d, same fill rule (printed offers, limit 0.97, 10 min, S USD,
displacement allowed) and same fee."""
from recompute import *
import sys
def run(d, S=50, wait_before=False):
    out={"early":[],"late":[]}
    for e in ev:
        m=e["markets"][0]; pz=[float(x) for x in json.loads(m["outcomePrices"])]
        if max(pz)<0.99: continue
        outs=json.loads(m["outcomes"]); yes_idx=0
        rate=(m.get("feeSchedule") or {}).get("rate") or 0.0
        te=edgar(e["slug"],m["endDate"])
        if te is None: continue
        rows=json.load(open(D+f"tapes/{m['conditionId']}.json"))
        pr=[]
        for r in rows:
            t=r["timestamp"]-3; p=r["price"]; oi=r["outcome_index"]
            y=p if oi==0 else 1-p
            pr.append((t,y,r["side"],oi,p,r["size"]))
        pr.sort()
        pre=[x for x in pr if x[0]<te-1800]
        ypre=pre[-1][1] if pre else 0.5
        trig=None
        for x in pr:
            if te-1800<=x[0]<=te+1800 and abs(x[1]-ypre)>=0.10:
                trig=x;break
        part="early" if m["endDate"][:10]<"2026-10-01" else "late"
        if trig is None: out[part].append((e["slug"],0,0.0,0));continue
        side=0 if trig[1]>ypre else 1   # outcome index we follow
        start=trig[0]+d
        cost=sh=fe=0.0
        for t,y,sd,oi,p,sz in pr:
            if t<start or t>=start+600: continue
            if oi==side and sd=="BUY": q=p
            elif oi!=side and sd=="SELL": q=1-p
            else: continue
            if q>0.97: continue
            room=S-cost
            if room<=1e-9: break
            n=min(sz,room/q); cost+=n*q; sh+=n; fe+=n*fee(q,rate)
        win = 1.0 if pz[side]>0.99 else 0.0
        net=sh*win-cost-fe
        out[part].append((e["slug"],cost>0,net,trig[0]-te))
    return out
import random
def boot(v,n=4000):
    r=random.Random(7);k=len(v)
    s=sorted(sum(v[r.randrange(k)] for _ in range(k)) for _ in range(n));return s[int(.025*n)],s[int(.975*n)-1]
for d in (5,10,30):
    o=run(d)
    for part in ("early","late"):
        v=[x[2] for x in o[part]];f=[x for x in o[part] if x[1]]
        lo,hi=boot(v)
        wins=sum(1 for x in f if x[2]>0)
        print(f"blind follower d={d:>2} S=50 {part}: markets {len(v)} triggered {sum(1 for x in o[part] if x[3] is not None and x[1] is not None)} filled {len(f)} sum net {sum(v):8.2f} CI {lo:.0f}..{hi:.0f}  winners among filled {wins}/{len(f)}  worst {min([x[2] for x in f] or [0]):.1f}")
    if d==5:
        f=sorted([x for x in o['late'] if x[1]],key=lambda x:x[2]);print("  late filled worst3:",[(x[0][:22],round(x[2],1)) for x in f[:3]],"best3:",[(x[0][:22],round(x[2],1)) for x in f[-3:]])
