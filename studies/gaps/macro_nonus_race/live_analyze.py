"""Part 2b analysis: when did StatCan show the September GDP number, what did the books do, and what does the tape say.
Inputs: data/gaps_macro_nonus/live_statcan.jsonl; tape of the 6 markets (downloaded here, cached). Output: out/live_statcan.json"""
import collections, gzip, json, os, time
from pmlab import dataapi

T = 1796045400
D = "/home/user/polymarket-lab/data/gaps_macro_nonus"
rows = [json.loads(l) for l in open(f"{D}/live_statcan.jsonl")]
out = {"T_utc": "2026-11-30 13:30:00"}

# clock: CLOB /time (server epoch seconds) vs our receive time
off = []
for r in rows:
    if r.get("src") == "clobtime" and r.get("status") == 200:
        try:
            srv = float(r["body"].strip())
            off.append(round(srv - (r["t0"] + r["t1"]) / 2, 2))
        except Exception:
            pass
out["clock_offset_server_minus_local_s"] = off

# first change per source
by = collections.defaultdict(list)
for r in rows:
    by[r["src"]].append(r)
chg = {}
for src in ("ind1", "ind1_bust", "article", "wds"):
    rs = sorted([r for r in by[src] if "t0" in r], key=lambda r: r["t0"])
    if not rs:
        continue
    first = rs[0]
    ev = []
    prev = (first.get("status"), first.get("sha"))
    for r in rs[1:]:
        cur = (r.get("status"), r.get("sha"))
        if cur != prev:
            ev.append({"t0_rel": round(r["t0"] - T, 2), "t1_rel": round(r["t1"] - T, 2) if "t1" in r else None,
                       "status": r.get("status"), "len": r.get("len"), "h": r.get("h"),
                       "snip": r.get("gdp_snip") or r.get("title") or r.get("body") or r.get("first_verb")})
            prev = cur
    lat = [round(r["t1"] - r["t0"], 3) for r in rs if "t1" in r]
    chg[src] = {"n": len(rs), "errors": sum(1 for r in rs if "err" in r), "first_status": first.get("status"),
                "latency_med": sorted(lat)[len(lat) // 2] if lat else None, "latency_max": max(lat) if lat else None,
                "changes": ev[:6],
                "last": {k: rs[-1].get(k) for k in ("status", "len", "gdp_snip", "title", "body", "first_verb", "h")}}
out["sources"] = chg

# books: best ask/bid per token over time (Yes tokens)
bk = []
for r in sorted(by["books"], key=lambda r: r.get("t0", 0)):
    if "books" not in r:
        continue
    bk.append({"t1_rel": round(r["t1"] - T, 2), "tops": [(b["tok"], b["bids"][0][0] if b["bids"] else None,
                                                        b["asks"][0][0] if b["asks"] else None,
                                                        round(sum(p * z for p, z in b["asks"] if p <= 0.95), 1))
                                                       for b in r["books"]]})
out["books"] = bk

# tape of the 6 markets
ev = [e for e in json.load(gzip.open("/home/user/polymarket-lab/data/gaps_sched_census/events_open.json.gz"))
      if e["slug"] == "canada-gdp-september-2026-mom"][0]
tape = {}
for m in ev["markets"]:
    path = f"{D}/tapes/live_{m['conditionId']}.json"
    rs = []
    for r in dataapi.iter_trades(condition=m["conditionId"]):
        if r["timestamp"] < T - 3600:
            break
        rs.append([r["timestamp"], r["side"], r.get("outcome"), float(r["price"]), float(r["size"]), (r.get("proxy_wallet") or "")[:10]])
    json.dump(rs, open(path, "w"))
    tape[m["question"][-40:]] = sorted([x for x in rs if T - 30 <= x[0] <= T + 120])
out["tape_T-30_T+120"] = tape
json.dump(out, open("/home/user/polymarket-lab/studies/gaps/macro_nonus_race/out/live_statcan.json", "w"), indent=0)
print(json.dumps({k: out[k] for k in ("clock_offset_server_minus_local_s",)}, indent=0))
for s, v in chg.items():
    print(s, v["n"], v["errors"], v["first_status"], v["latency_med"], v["latency_max"])
    for c in v["changes"]:
        print("   ", c["t0_rel"], c["t1_rel"], c["status"], c["len"], str(c["snip"])[:150], c["h"])
for b in bk:
    if -12 <= b["t1_rel"] <= 40:
        print(b["t1_rel"], b["tops"])
for q, rs in tape.items():
    print(q)
    for x in rs[:25]:
        print("   ", x[0] - T, x[1:])
