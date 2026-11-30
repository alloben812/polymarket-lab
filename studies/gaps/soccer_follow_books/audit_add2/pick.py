import hashlib, glob, os, json, pandas as pd
D="/home/user/polymarket-lab/data/soccer_follow_books"
tags=sorted({os.path.basename(p).split('.')[0] for p in glob.glob(D+"/add2/rows/*.events.parquet")})
out=[]
for t in tags:
    e=pd.read_parquet(f"{D}/add1/events/{t}.parquet"); n=int((e.D==5).sum())
    out.append((hashlib.sha1(t.encode()).hexdigest(),t,n))
out.sort()
pick=[x for x in out if x[2]>=3][:4]
print(len(tags),"processed hours"); print(pick)
json.dump(pick,open("picked.json","w"))
