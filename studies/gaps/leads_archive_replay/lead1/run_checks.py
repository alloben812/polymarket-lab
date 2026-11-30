"""Choose filled tickets for the trade-row check and run check_trades.py hour by hour (one download at a time).
Selection fixed before the analysis: every losing ticket, the 5 filled tickets with the lowest entry price, and 5 more
drawn at random (seed 1) from the remaining filled tickets.
usage: python3 -I run_checks.py <data_dir> <study_dir>"""
import json, os, random, subprocess, sys, shutil
import pandas as pd

D, S = sys.argv[1:3]
T = pd.read_csv(os.path.join(S, "out", "tickets.csv"))
F = T[(T.status == "filled")].copy()
MK = {}
for l in open(os.path.join(D, "markets.jsonl")):
    try:
        r = json.loads(l)
    except ValueError:
        continue
    MK[r["slug_asked"]] = r
sel = list(F[F.won == 0].index) + list(F.sort_values("avg").index[:5])
rest = [i for i in F.index if i not in sel]
random.Random(1).shuffle(rest)
sel = list(dict.fromkeys(sel + rest[:5]))
items = []
for i in sel:
    r = F.loc[i]
    m = MK[r.slug]
    up_i = m["outcomes"].index("Up")
    fav_tok = m["tokens"][up_i] if r.fav == "Up" else m["tokens"][1 - up_i]
    items.append({"tag": r.tag, "cid": r.cid, "slug": r.slug, "t_fill_ms": int(r.t_d_ms) + 1000, "fav_token": fav_tok,
                  "limit": float(r.limit), "avg": float(r.avg), "shares": float(r.shares), "won": float(r.won)})
CK = os.path.join(D, "checks"); os.makedirs(CK, exist_ok=True)
json.dump(items, open(os.path.join(CK, "tickets.json"), "w"))
res = []
for tag in sorted(set(x["tag"] for x in items)):
    rc = subprocess.run(["bash", os.path.join(S, "fetch_hour.sh"), tag, os.path.join(D, "raw")]).returncode
    if rc == 0:
        o = os.path.join(CK, f"{tag}.json")
        subprocess.run(["python3", "-I", os.path.join(S, "check_trades.py"), os.path.join(D, "raw", tag),
                        os.path.join(CK, "tickets.json"), o])
        if os.path.exists(o):
            res += json.load(open(o))
    shutil.rmtree(os.path.join(D, "raw", tag), ignore_errors=True)
json.dump(res, open(os.path.join(S, "out", "trade_check.json"), "w"), indent=1)
print("checked", len(res), "of", len(items))
