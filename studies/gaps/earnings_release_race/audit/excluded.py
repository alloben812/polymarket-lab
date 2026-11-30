from recompute import *
n=0
for e in ev:
    m=e["markets"][0]
    pz=[float(x) for x in json.loads(m["outcomePrices"])]
    if max(pz)<0.99: continue
    if edgar(e["slug"],m["endDate"]) is not None: continue
    t=e["slug"].split("-")[0].lower(); c=tick.get(t)
    f=D+f"edgar/CIK{c:010d}.json" if c else None
    has= bool(f and os.path.exists(f))
    near=None
    if has:
        r=json.load(open(f))["filings"]["recent"]; ed=T(m["endDate"])
        cands=[(abs(T(a)-ed)/86400,a[:16],i) for form,i,a in zip(r["form"],r["items"],r["acceptanceDateTime"]) if form=="8-K" and "2.02" in (i or "")]
        near=sorted(cands)[:1]
    print(e["slug"][:55],m["endDate"][:10],"ticker->cik",bool(c),"file",has,"nearest 2.02 8-K",near)
