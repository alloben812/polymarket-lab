"""Decision-by-decision comparison of the auditor's replay (h_<tag>.json) with the author's tickets.csv (main variant)
and the author's windows.csv (conditions 1-3 counts). usage: python3 -I cmp_dec.py <audit_dir> <tickets_csv> <windows_csv>"""
import sys, os, glob, json, csv

d, tk_p, win_p = sys.argv[1:4]
H = {os.path.basename(p)[2:-5]: json.load(open(p)) for p in sorted(glob.glob(f"{d}/h_*.json"))}
T = [r for r in csv.DictReader(open(tk_p)) if r["variant"] == "main" and r["tag"] in H]
W = {}
for r in csv.DictReader(open(win_p)):
    if r.get("tag") in H:
        W[r["slug"]] = r
A = {(r["slug"], int(r["s"])): r for r in T}
M = {}
for tag, h in H.items():
    for x in h["decisions"]:
        M[(x["slug"], x["s"])] = x
keys = sorted(set(A) | set(M))
fields = ["status", "limit", "shares", "notional", "fee", "result"]
nd = sum(len(h["decisions"]) for h in H.values())
print("hours", len(H), "my decisions", nd, "author decisions", len(T), "union", len(keys))
agree = 0
for k in keys:
    a, m = A.get(k), M.get(k)
    if a is None or m is None:
        print("ONLY", "author" if m is None else "auditor", k, (a or m).get("status"), (m or {}).get("ask_td"), (a or {}).get("ask_td"))
        continue
    diffs = []
    if a["status"] != m["status"]:
        diffs.append(("status", a["status"], m["status"]))
    for f in ["limit", "shares", "notional", "fee", "result", "ask_td"]:
        av = a.get(f); mv = m.get(f)
        av = float(av) if av not in (None, "") else None
        if (av is None) != (mv is None) or (av is not None and abs(av - mv) > 1e-6):
            diffs.append((f, av, mv))
    if a["fav"] != m["fav"]:
        diffs.append(("fav", a["fav"], m["fav"]))
    if diffs:
        print("DIFF", k, diffs)
    else:
        agree += 1
print("identical decisions", agree, "of", len(keys))
# my counter stops at a fill; compare conditions 1-3 only on windows with no fill on either side
ws = [w for h in H.values() for w in h["windows"] if not w["filled"] and w["slug"] in W and W[w["slug"]]["main_filled"] == "False"]
c_me = sum(w["c123"] for w in ws)
c_au = sum(int(float(W[w["slug"]]["n_c123"] or 0)) for w in ws)
diffw = [(w["slug"], w["c123"], W[w["slug"]]["n_c123"]) for w in ws if w["c123"] != int(float(W[w["slug"]]["n_c123"] or 0))]
print("cond 1-3 seconds on", len(ws), "unfilled windows: auditor", c_me, "author (windows.csv)", c_au, "windows differing", diffw[:10])
md = [sum(h["match_dec"][0] for h in H.values()), sum(h["match_dec"][1] for h in H.values())]
mf = [sum(h["match_fill"][0] for h in H.values()), sum(h["match_fill"][1] for h in H.values())]
print("my replay vs recorded best_bid_ask: decision moments", md, "fill moments", mf)
print("per filled decision: prints within 10 s / at-or-better-than-limit / of those after the fill / shares at-or-better")
for k in sorted(M):
    x = M[k]
    if x["status"] in ("filled", "missed", "below_min"):
        print(" ", k[0], x["s"], x["fav"], x["status"], "ask_td", x["ask_td"], "ask_fill", x.get("ask_fill"), "avg", round(x["avg"], 3) if x.get("avg") else None,
              "res", round(x["result"], 2) if x.get("result") is not None else None, "prints", x.get("prints_10s"), x.get("prints_ok_10s"), x.get("prints_ok_after"), round(x.get("shares_ok_10s", 0)))
