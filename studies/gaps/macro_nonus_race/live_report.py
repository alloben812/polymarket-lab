"""Part 2b report: reads the live poll of the Canada GDP release (data/gaps_macro_nonus/live_statcan.jsonl)
and prints when each source showed the number and what the Polymarket books did, second by second.
Written by the coordinator session before the release (2026-11-30 13:12 UTC); it reads only the recorded file
and the market labels saved before the release (canada_event.json). Usage: python3 -I live_report.py [--json out]"""
import json, statistics, sys

D = "/home/user/polymarket-lab/data/gaps_macro_nonus"
T = 1796045400  # 2026-11-30 13:30:00 UTC


def off(t):
    return round(t - T, 3)


rows = [json.loads(x) for x in open(f"{D}/live_statcan.jsonl") if x.strip()]
ev = json.load(open(f"{D}/canada_event.json"))
label = {m["yes"][-8:]: m["label"] for m in ev["markets"]}
by = {}
for r in rows:
    by.setdefault(r.get("src"), []).append(r)
out = {"T": T, "sources": {}, "notes": [r.get("text") for r in by.get("note", [])]}

print("records per source:", {k: len(v) for k, v in by.items()})
for src in ("ind1", "article", "wds", "books", "clobtime"):
    rs = by.get(src, [])
    ok = [r for r in rs if "err" not in r]
    lat = [r["t1"] - r["t0"] for r in ok]
    st = {}
    for r in ok:
        st[r["status"]] = st.get(r["status"], 0) + 1
    print(f"{src:9s} requests {len(rs):3d} errors {len(rs) - len(ok):2d} statuses {st} "
          f"latency median {statistics.median(lat) if lat else None!s:.6} max {max(lat) if lat else None!s:.6} "
          f"first {off(rs[0]['t0']) if rs else None} last {off(rs[-1]['t0']) if rs else None}")
    out["sources"][src] = {"n": len(rs), "errors": len(rs) - len(ok), "statuses": st,
                           "latency_median": statistics.median(lat) if lat else None}

# clock: CLOB server time (whole seconds) against the local clock
ck = []
for r in by.get("clobtime", []):
    if "err" in r:
        continue
    try:
        srv = int(r["body"].strip().strip('"'))
        ck.append((off(r["t0"]), round(srv - r["t0"], 3), round(srv - r["t1"], 3)))
    except Exception:
        pass
print("clock: (offset of request, server-minus-send, server-minus-receive):", ck)
out["clock"] = ck

# WDS: last "not released" and first data
wds = [r for r in by.get("wds", []) if "err" not in r]
last_old = first_new = None
for r in wds:
    body = r.get("body") or ""
    released = r["status"] == 200 and "not released" not in body and "SUCCESS" in body
    if released and first_new is None:
        first_new = r
    if not released and first_new is None:
        last_old = r
print("\nWDS API")
if last_old:
    print("  last answer without the number: sent", off(last_old["t0"]), "received", off(last_old["t1"]),
          "status", last_old["status"], (last_old.get("body") or "")[:80])
if first_new:
    print("  first answer with the number:   sent", off(first_new["t0"]), "received", off(first_new["t1"]),
          "status", first_new["status"], (first_new.get("body") or "")[:300])
else:
    print("  the API never returned the number inside the window")
out["wds"] = {"last_old_sent": off(last_old["t0"]) if last_old else None,
              "last_old_recv": off(last_old["t1"]) if last_old else None,
              "first_new_sent": off(first_new["t0"]) if first_new else None,
              "first_new_recv": off(first_new["t1"]) if first_new else None,
              "first_new_body": (first_new.get("body") or "")[:300] if first_new else None}
seq = [(off(r["t0"]), r["status"], (r.get("h") or {}).get("Date") or (r.get("h") or {}).get("date")) for r in wds]
print("  status by request (offset, status, Date header):")
for x in seq:
    if -6 <= x[0] <= 20:
        print("   ", x)

# pages
for src, key in (("ind1", "gdp_snip"), ("article", "title")):
    rs = [r for r in by.get(src, []) if "err" not in r]
    print(f"\npage {src}")
    prev = None
    changes = []
    for r in rs:
        sig = (r["status"], r.get("sha"), r.get(key))
        if prev is not None and sig != prev:
            changes.append(r)
        prev = sig
    if rs:
        print("  first record:", off(rs[0]["t0"]), rs[0]["status"], rs[0].get("len"), rs[0].get(key), rs[0].get("first_verb"))
    for r in changes[:8]:
        print("  change seen: sent", off(r["t0"]), "received", off(r["t1"]), "status", r["status"], "len", r.get("len"),
              "|", r.get(key), "|", r.get("first_verb"), "| has_sept", r.get("has_sept"), "| headers", r.get("h"))
    out[src] = [{"sent": off(r["t0"]), "recv": off(r["t1"]), "status": r["status"], key: r.get(key),
                 "first_verb": r.get("first_verb"), "has_sept": r.get("has_sept")} for r in changes[:8]]
    if not changes:
        print("  no change inside the window")

# books
print("\nPolymarket books (YES token of each bucket): best bid / best ask [size at ask], by request")
bk = [r for r in by.get("books", []) if "err" not in r]
toks = list(label.keys())
print("  offset   " + " | ".join(f"{label[t]:>14s}" for t in toks))
tl = []
prev = None
for r in bk:
    cur = {}
    for b in r.get("books", []):
        a = b["asks"][0] if b["asks"] else None
        d = b["bids"][0] if b["bids"] else None
        cur[b["tok"]] = (d[0] if d else None, a[0] if a else None, a[1] if a else None, b.get("ts"))
    sig = {k: v[:2] for k, v in cur.items()}
    o = off(r["t1"])
    changed = prev is not None and sig != prev
    if changed or prev is None or -3 <= o <= 3 or abs(o - round(o / 10) * 10) < 0.6:
        print(f"  {o:+8.2f} " + " | ".join(
            (f"{cur[t][0]!s:>5}/{cur[t][1]!s:<5}[{int(cur[t][2]) if cur[t][2] else 0:>4}]" if t in cur else " " * 14)
            for t in toks) + ("  <- changed" if changed else ""))
    if changed:
        tl.append({"recv": o, "sent": off(r["t0"]),
                   "book_ts_max": max((int(v[3]) for v in cur.values() if v[3]), default=None),
                   "quotes": {label[k]: v[:3] for k, v in cur.items() if k in label}})
    prev = sig
out["book_changes"] = tl[:40]
first_after = [x for x in tl if x["recv"] >= -1.0]
print("\nfirst book change at or after T-1 s: ", first_after[0] if first_after else None)
if first_after and first_after[0]["book_ts_max"]:
    print("  exchange time of that book state: T", round(first_after[0]["book_ts_max"] / 1000 - T, 3), "s")

# stale depth on every bucket: asks at or below 0.90, per request (shares and dollars), to see how long cheap offers stood
print("\noffers at or below 0.90 on each bucket (shares / USD), by request, from T-5 s:")
for r in bk:
    o = off(r["t1"])
    if o < -5 or o > 70:
        continue
    cells = []
    for t in toks:
        b = next((x for x in r.get("books", []) if x["tok"] == t), None)
        if not b:
            cells.append(" " * 14); continue
        sh = sum(z for p, z in b["asks"] if p <= 0.90)
        usd = sum(p * z for p, z in b["asks"] if p <= 0.90)
        cells.append(f"{int(sh):>6}/{int(usd):<6}")
    if -5 <= o <= 15 or abs(o - round(o / 5) * 5) < 0.6:
        print(f"  {o:+8.2f} " + " | ".join(f"{c:>14s}" for c in cells))

if "--json" in sys.argv:
    json.dump(out, open(sys.argv[sys.argv.index("--json") + 1], "w"), indent=1)
