"""Compare the auditor's gamma pull with the author's market list. usage: python3 -I cmp_list.py <author_markets_jsonl> <auditor_gamma_jsonl>"""
import sys, json
au = {}
for ln in open(sys.argv[1]):
    r = json.loads(ln); au[r["slug"]] = r
me = {}
for ln in open(sys.argv[2]):
    r = json.loads(ln); me[r["slug_asked"]] = r["m"]
n = miss_me = miss_au = diff = 0; days = set(); ev = 0
for s, m in me.items():
    a = au.get(s)
    if a is None:
        continue
    n += 1
    if m is None: miss_me += 1
    if not a.get("cid"): miss_au += 1
    if m is None or not a.get("cid"):
        if (m is None) != (not a.get("cid")): diff += 1; print("presence differs", s)
        continue
    same = (m["conditionId"] == a["cid"] and json.loads(m["clobTokenIds"]) == a["tokens"] and json.loads(m["outcomes"]) == a["outcomes"]
            and json.loads(m["outcomePrices"]) == a["op"] and float(m.get("orderMinSize") or 5) == float(a.get("orderMinSize") or 5))
    if not same:
        diff += 1; print("field differs", s)
    if json.loads(m["outcomePrices"]) not in (["1", "0"], ["0", "1"]): ev += 1
print("compared slugs", n, "missing in my pull", miss_me, "missing in author's", miss_au, "differences", diff, "non 0/1 outcomes", ev)
print("author list size", len(au), "with cid", sum(1 for a in au.values() if a.get("cid")))
