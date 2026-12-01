"""Spot check of the raw inputs against the live public APIs on a hash-fixed sample.
Sample: the 4 placed v4 report ladders with the smallest sha1(event slug). For each: CLOB GET /prices-history of the
modal Yes token over [T-3h, T] (fidelity 30) -> own print; gamma /events?slug -> outcomePrices of the modal market.
Rules: round2/COMMON.md (UA research-probe/1.0, >= 2 s between requests per host, 429 -> 90 s, 403 final).
"""
import hashlib, importlib.util, json, os, time, urllib.request, urllib.parse
A = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rc", os.path.join(A, "recompute.py"))
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
UA = "research-probe/1.0"
last = {}
def get(url):
    h = urllib.parse.urlsplit(url).netloc
    w = last.get(h, 0) + 2.5 - time.monotonic()
    if w > 0: time.sleep(w)
    last[h] = time.monotonic()
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"}), timeout=60) as r:
        return json.loads(r.read())

rows = rc.run("report", ("economics", "counters"), 4)
pl = sorted([r for r in rows if r["status"] == "placed"], key=lambda r: hashlib.sha1(r["event"].encode()).hexdigest())[:4]
res = []
for r in pl:
    l = next(x for x in rc.ladders if x["event"] == r["event"])
    T, bks = rc.ladder_state(l, 6)
    mod = max(bks, key=lambda b: b["pr"])
    tok = next(m["yes_token"] for m in rc.mk[r["event"]] if m["cid"] == mod["cid"])
    ph = get(f"https://clob.polymarket.com/prices-history?market={tok}&startTs={T-10800}&endTs={T}&fidelity=30")
    seq = sorted((int(p["t"]), float(p["p"])) for p in ph.get("history", []))
    live_pr = rc.print_at(seq, T)
    ev = get("https://gamma-api.polymarket.com/events?slug=" + urllib.parse.quote(r["event"]))
    ev = ev[0] if isinstance(ev, list) else ev
    gm = next(m for m in ev["markets"] if m["conditionId"] == mod["cid"])
    res.append(dict(event=r["event"], T=T, stored_print=mod["pr"], live_print=live_pr, stored_yes=mod["yes"],
                    live_outcome=gm.get("outcomePrices"), n_live_pts=len(seq)))
    print(res[-1], flush=True)
json.dump(res, open(os.path.join(A, "spot_fetch_out.json"), "w"), indent=1)
