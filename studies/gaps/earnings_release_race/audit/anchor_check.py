import json, statistics as st
from recompute import *
rows=[]; noedgar=[]
for e in ev:
    m=e["markets"][0]; pz=[float(x) for x in json.loads(m["outcomePrices"])]
    if max(pz)<0.99: continue
    outs=json.loads(m["outcomes"]); wl=outs[pz.index(max(pz))]
    te=edgar(e["slug"],m["endDate"]); pr=prints(m,wl)
    if not pr: continue
    # reveal = first print with q>=0.95 that is followed by no print below 0.5 later (sticky), among winner-eq prices
    qs=[(t,q) for t,q,s,k,w in pr]
    rev=None
    for i,(t,q) in enumerate(qs):
        if q>=0.95 and all(x[1]>0.6 for x in qs[i:]): rev=t;break
    # price level 1h before reveal
    pre=[q for t,q in qs if rev and t<rev-3600]
    rows.append((e["slug"],m["endDate"][:10],te,rev,pre[-1] if pre else None))
    if te is None: noedgar.append((e["slug"],rev,m["endDate"]))
unc=[r for r in rows if r[2] and r[3] and r[4] is not None and r[4]<0.9]
d=[r[3]-r[2] for r in unc]
print("uncertain markets with edgar:",len(unc)," reveal within +-30min of EDGAR:",sum(abs(x)<=1800 for x in d)," earlier than -30min:",sum(x<-1800 for x in d)," later than +30min:",sum(x>1800 for x in d))
print("first 25 far ones:")
for r in sorted(unc,key=lambda r:-abs(r[3]-r[2]))[:25]:
    print(r[0],r[1],"edgar",datetime.fromtimestamp(r[2],timezone.utc).strftime("%m-%d %H:%M"),"reveal-edgar(min) %.0f"%((r[3]-r[2])/60),"pre %.2f"%r[4])
print("no-edgar markets:",len(noedgar))
for s,rv,end in noedgar[:40]: print(" ",s,end[:10], "reveal", datetime.fromtimestamp(rv,timezone.utc).strftime("%m-%d %H:%M") if rv else None)
