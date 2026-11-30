"""Whole-market tapes for the frozen sample, newest first (protocol Data 3). Cached in data/gaps_sched_census/tapes/."""
import gzip, json, os, sys, time
from pmlab import dataapi

D = "/home/user/polymarket-lab/data/gaps_sched_census"
os.makedirs(f"{D}/tapes", exist_ok=True)
S = json.load(open(f"{D}/sample.json"))
CAP = 20_000
order = {f: i for i, f in enumerate(S["eligible"])}
jobs = []
for e in S["events"]:
    for m in e["markets"]:
        if m["winner"] is None:
            continue
        jobs.append((0 if e["part"] == "late" else 1, order[e["family"]], e, m))
jobs.sort(key=lambda x: (x[0], x[1]))
t0 = time.time()
for i, (_, _, e, m) in enumerate(jobs):
    path = f"{D}/tapes/{m['cond']}.json.gz"
    if os.path.exists(path):
        continue
    stop_ts = (e["T"] - 900) if e["T"] else None
    rows, n, status, crossed, extra = [], 0, "complete", False, 0
    try:
        for r in dataapi.iter_trades(condition=m["cond"]):
            rows.append([r["timestamp"], r["side"], r.get("outcome_index"), r.get("outcome"), float(r["price"]),
                         float(r["size"]), r.get("proxy_wallet")])
            n += 1
            if stop_ts and r["timestamp"] < stop_ts:
                crossed = True
            if crossed:
                extra += 1
                if extra >= 1000:
                    status = "stopped 1000 rows after crossing T-900"; break
            if n >= CAP:
                status = "cap"; break
    except Exception as ex:  # noqa
        status = "error: " + str(ex)[:200]
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt") as f:
        json.dump({"cond": m["cond"], "status": status, "n": n, "rows": rows}, f)
    os.replace(tmp, path)
    print(f"{i:4d}/{len(jobs)} {e['family']:<20} {e['part']:<5} n={n:>6d} {status[:40]} {m['slug'][:50]} {round(time.time()-t0)}s", flush=True)
print("done", round(time.time() - t0))
