"""Addendum 2 compute stage: runs add2_compute.py per hour on the kept extracts (add2_fetch.py makes them).
usage: python3 -I add2_driver.py <data_dir> <study_dir> <n_workers>
Hours with a failed download (fetch_done.jsonl 'failed') are dropped and counted. Per hour: filter noprev (extracts: cur, next) and filter prev
(extracts: previous hour's full extract, cur, next) for the events that need the previous hour. Stop: touch <data_dir>/add2/STOP2."""
import sys, os, json, subprocess, time
from multiprocessing import Pool
import pandas as pd

D, S, NW = sys.argv[1], sys.argv[2], int(sys.argv[3])
A = f"{D}/add2"
ORDER = json.load(open(f"{D}/planned_hours.json"))["order"][:79]
os.makedirs(f"{A}/rows", exist_ok=True)


def nxt(tag, k):
    return (pd.Timestamp(tag.replace("T", " ") + ":00") + pd.Timedelta(hours=k)).strftime("%Y-%m-%dT%H")


def pth(tag, kind, host):
    p = f"{A}/extract/{host}/{tag}.{kind}.pkl"
    return p if os.path.exists(p) else None


def hour(rec):
    tag = rec["tag"]
    if os.path.exists(f"{A}/STOP2"):
        return {"tag": tag, "skipped": True}
    t = time.time()
    cur = pth(tag, "cur", tag)
    nx = pth(nxt(tag, 1), "next", tag) or pth(nxt(tag, 1), "cur", nxt(tag, 1)) if rec.get("need_next") else None
    pv = pth(nxt(tag, -1), "cur", nxt(tag, -1)) or pth(nxt(tag, -1), "cur", tag)
    out = {"tag": tag, "rc": []}
    ev = f"{D}/add1/events/{tag}.parquet"
    for filt, files in (("noprev", [cur] + ([nx] if nx else [])), ("prev", ([pv, cur] + ([nx] if nx else [])) if (rec.get("need_prev") and pv) else None)):
        if files is None:
            continue
        pre = f"{A}/rows/{tag}.{filt}"
        with open(f"{A}/logs/{tag}.compute.log", "a") as fh:
            rc = subprocess.run(["python3", "-I", f"{S}/add2_compute.py", ev, f"{D}/markets.parquet", filt, pre] + files, stdout=fh, stderr=subprocess.STDOUT).returncode
        out["rc"].append(rc)
    out["seconds"] = round(time.time() - t, 1)
    out["finished_utc"] = time.strftime("%H:%M:%S", time.gmtime())
    with open(f"{A}/compute_done.jsonl", "a") as fh:
        fh.write(json.dumps(out) + "\n")
    return out


if __name__ == "__main__":
    recs = {}
    for l in open(f"{A}/fetch_done.jsonl"):
        r = json.loads(l)
        if not r.get("skipped"):
            recs[r["tag"]] = r
    done = set()
    if os.path.exists(f"{A}/compute_done.jsonl"):
        done = {json.loads(l)["tag"] for l in open(f"{A}/compute_done.jsonl") if all(c == 0 for c in json.loads(l)["rc"])}
    todo = [recs[t] for t in ORDER if t in recs and not recs[t].get("failed") and t not in done]
    print("compute start", time.strftime("%H:%M:%S", time.gmtime()), "todo", len(todo), "failed hours", [t for t in ORDER if t in recs and recs[t].get("failed")], flush=True)
    with Pool(NW) as pool:
        for r in pool.imap(hour, todo, chunksize=1):
            print(json.dumps(r), flush=True)
    print("compute finished", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
