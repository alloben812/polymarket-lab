"""R4-05: gamma market records for the esports candidates (created in the window; R4-04 did not request them).
Copy of R4-04 s1_gamma.py with other paths. 100 condition ids per request, one request per
2.1 s, User-Agent research-probe/1.0, 429 -> pause 90 s, 403 -> stop for good. Appends to gamma_births.jsonl; gamma_tried.txt
lists chunks done (resume-safe). Host: gamma-api.polymarket.com (allowed by round2/COMMON.md)."""
import os as _os
_REPO = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), *([".."] * 4)))
import json, os, subprocess, sys, time
import pyarrow.parquet as pq
OUT = (_REPO + "/data/round4_r05_birth_favourite")
UA = "research-probe/1.0"
LOG = f"{OUT}/gamma_requests.log"
_last = [0.0]

def log(msg):
    with open(LOG, "a") as f:
        f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + msg + "\n")

def get(cids, closed):
    q = "&".join("condition_ids=" + c for c in cids) + f"&limit={len(cids)}&closed={closed}"
    for a in range(4):
        wait = 2.1 - (time.time() - _last[0])
        if wait > 0: time.sleep(wait)
        _last[0] = time.time()
        r = subprocess.run(["curl", "-s", "--compressed", "-A", UA, "--max-time", "60", "-w", "\n%{http_code}",
                            "https://gamma-api.polymarket.com/markets?" + q], capture_output=True, text=True)
        body, _, code = r.stdout.rpartition("\n")
        log(f"GET markets n={len(cids)} closed={closed} -> {code}")
        if code == "200":
            try: return json.loads(body)
            except Exception: pass
        if code == "403":
            log("403 final for host; stopping"); raise SystemExit(2)
        if code == "429":
            log("429 pause 90 s"); time.sleep(90)
        else:
            time.sleep(3 + 5 * a)
    return []

def run():
    c = pq.read_table(f"{OUT}/cands.parquet", columns=["cid", "nm_hour", "klass"]).to_pydict()
    want = [x for _, x in sorted((h, x) for x, h, k in zip(c["cid"], c["nm_hour"], c["klass"]) if k == "esports" and "2026-11-25T01" <= h <= "2026-11-28T19")]
    tp, op = f"{OUT}/gamma_tried_esports.txt", f"{OUT}/gamma_esports.jsonl"
    tried = set(open(tp).read().split()) if os.path.exists(tp) else set()
    todo = [x for x in want if x not in tried]
    log(f"start want={len(want)} todo={len(todo)}")
    fo, ft = open(op, "a"), open(tp, "a")
    for i in range(0, len(todo), 100):
        chunk = todo[i:i + 100]; found = {}
        for closed in ("true", "false"):
            rest = [x for x in chunk if x not in found]
            if not rest: break
            for m in get(rest, closed):
                cid = m.get("conditionId")
                if not cid: continue
                ev = (m.get("events") or [None])[0]
                ev = ev if isinstance(ev, dict) else {}
                found[cid] = {"cid": cid, "slug": m.get("slug"), "createdAt": m.get("createdAt"), "startDate": m.get("startDate"),
                              "endDate": m.get("endDate"), "closedTime": m.get("closedTime"), "closed": m.get("closed"),
                              "outcomePrices": m.get("outcomePrices"), "outcomes": m.get("outcomes"), "orderMinSize": m.get("orderMinSize"),
                              "negRisk": m.get("negRisk"), "negRiskOther": m.get("negRiskOther"),
                              "acceptingOrdersTimestamp": m.get("acceptingOrdersTimestamp"), "clobTokenIds": m.get("clobTokenIds"),
                              "event_id": ev.get("id"), "event_slug": ev.get("slug"), "event_negRiskAugmented": ev.get("negRiskAugmented"),
                              "event_enableNegRisk": ev.get("enableNegRisk"), "event_markets": None}
        for v in found.values(): fo.write(json.dumps(v) + "\n")
        ft.write("\n".join(chunk) + "\n"); fo.flush(); ft.flush()
    log("finished")

if __name__ == "__main__":
    run()
