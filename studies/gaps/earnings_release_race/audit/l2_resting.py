"""Audit: how many markets still show a winner-side best ask far below 1 (stale resting offer) at EDGAR + 31 s,
read directly from the L2 archive (exchange time), independent of whether anybody traded it."""
from recompute import *
import pyarrow.parquet as pq, pandas as pd
L2=D+"l2/"
cache={}
def hour(h):
    n=h.strftime("%Y-%m-%dT%H")+".earnings.parquet"
    if n not in cache:
        f=L2+n
        cache[n]=pq.read_table(f,columns=["event_type","timestamp","market","asset_id","best_bid","best_ask","price","size","side"]).to_pandas() if os.path.exists(f) else None
    return cache[n]
res=[]
for e in ev:
    m=e["markets"][0]
    if m["endDate"][:10]<"2026-10-01": continue
    pz=[float(x) for x in json.loads(m["outcomePrices"])]
    if max(pz)<0.99: continue
    te=edgar(e["slug"],m["endDate"])
    if te is None or te>datetime(2026,11,26,19,tzinfo=timezone.utc).timestamp(): continue
    wi=pz.index(max(pz)); tok=int(json.loads(m["clobTokenIds"])[wi]).to_bytes(32,"big"); cb=bytes.fromhex(m["conditionId"][2:])
    parts=[]; h=datetime.fromtimestamp(te-1800,timezone.utc).replace(minute=0,second=0,microsecond=0)
    while h.timestamp()<te+600:
        d=hour(h)
        if d is not None: parts.append(d[(d.market==cb)&(d.asset_id==tok)])
        h=h+timedelta(hours=1)
    if not parts: continue
    df=pd.concat(parts)
    df["tsec"]=(df["timestamp"]-pd.Timestamp("1970-01-01",tz="UTC")).dt.total_seconds()
    df=df[df.best_ask.notna()].sort_values("tsec")
    row={"slug":e["slug"],"te":te}
    for off in (-60,5,15,31,60):
        r=df[df.tsec<=te+off]
        row[off]=float(r.best_ask.iloc[-1]) if len(r) else None
    res.append(row)
print("late markets with L2 coverage:",len(res))
for off in (-60,5,15,31,60):
    v=[r[off] for r in res if r[off] is not None]
    print("winner best_ask at EDGAR%+d s: n=%d  <=0.50: %d  <=0.80: %d  <=0.90: %d  <=0.95: %d"%(off,len(v),sum(x<=.5 for x in v),sum(x<=.8 for x in v),sum(x<=.9 for x in v),sum(x<=.95 for x in v)))
print("markets where winner ask <=0.90 at +31s (stale resting liquidity visible):")
for r in res:
    if r[31] is not None and r[31]<=0.90: print(" ",r["slug"],"ask@-60 %s @5 %s @15 %s @31 %.3f @60 %s"%(r[-60],r[5],r[15],r[31],r[60]))
json.dump(res,open("l2_resting.json","w"))
