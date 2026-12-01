"""Fetch IEM AFOS text archive products (public domain, robots.txt allows /cgi-bin/). One request per pil, whole window."""
import sys; sys.path.insert(0,"/home/user/polymarket-lab/studies/gaps/round2/r04_monthly_precipitation")
import net
D="/home/user/polymarket-lab/data/r04_monthly_precipitation/txt/"
S="2026-08-31T00:00Z"; E="2026-12-01T02:00Z"
for pil in ["CLINYC","CLISEA","CLMNYC","CLMSEA","CF6NYC","CF6SEA"]:
    b=net.get(f"https://mesonet.agron.iastate.edu/cgi-bin/afos/retrieve.py?pil={pil}&sdate={S}&edate={E}&fmt=text&limit=9999",timeout=300)
    open(D+pil+".txt","w").write(b or "")
    print(pil,len(b) if b else None,flush=True)
