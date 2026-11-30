"""Check outcomes of all losing tickets and a random set of winners against gamma /markets?slug= (UA research-probe/1.0, 0.6 s gap).
usage: python3 -I outcomes.py <tickets.csv> <n_random> <seed>"""
import sys, json, time, gzip, urllib.request, urllib.parse, pandas as pd
T = pd.read_csv(sys.argv[1], dtype={"fav_token": str}); F = T[T.status == "filled"]
S = pd.concat([F[F.result < 0], F[F.result >= 0].sample(int(sys.argv[2]), random_state=int(sys.argv[3]))])
ok = bad = 0
for r in S.itertuples():
    time.sleep(0.6)
    rq = urllib.request.Request("https://gamma-api.polymarket.com/markets?" + urllib.parse.urlencode({"slug": r.slug, "closed": "true"}),
                                headers={"User-Agent": "research-probe/1.0", "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(rq, timeout=60) as h:
        b = h.read(); b = gzip.decompress(b) if h.headers.get("Content-Encoding") == "gzip" else b
    m = json.loads(b)[0]; toks = json.loads(m["clobTokenIds"]); op = json.loads(m["outcomePrices"])
    i = toks.index(r.fav_token) if r.fav_token in toks else None
    won = None if i is None else int(op[i] == "1")
    agree = won == int(r.won); ok += agree; bad += not agree
    if not agree or r.result < 0 and False: print("MISMATCH", r.slug, won, r.won)
print("checked", len(S), "losing", int((S.result < 0).sum()), "agree", ok, "disagree", bad)
