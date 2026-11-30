from recompute import *
import statistics as st
tot=0; ok=0; late_move=[]; nomove=[]; early_move=[]
for e in ev:
    m=e["markets"][0]; pz=[float(x) for x in json.loads(m["outcomePrices"])]
    if max(pz)<0.99: continue
    wl=json.loads(m["outcomes"])[pz.index(max(pz))]
    te=edgar(e["slug"],m["endDate"])
    if te is None: continue
    pr=prints(m,wl)
    pre=[x for x in pr if x[0]<te-1800]
    if not pre or pre[-1][1]>=0.5: continue
    tot+=1
    mv=[x for x in pr if x[0]>=te-1800 and x[1]>=0.9]
    if mv and mv[0][0]<=te+1800: ok+=1
    elif mv: late_move.append((e["slug"],(mv[0][0]-te)/60,pre[-1][1]))
    else: nomove.append((e["slug"],pre[-1][1], pr[-1][1]))
    # earlier than te-1800?
print("markets with winner<0.5 at te-30min:",tot," moved >=0.9 within te+-30min:",ok," moved later:",len(late_move)," never>=0.9 after:",len(nomove))
for r in sorted(late_move,key=lambda r:r[1]): print("late",r[0],"%.0f min"%r[1],"pre %.2f"%r[2])
for r in nomove: print("nomove",r)
