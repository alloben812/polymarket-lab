"""Hour loop for the football follow study: candidate hours in sha1 order, N worker processes, one archive download at a time.
usage: python3 -I driver.py <data_dir> <study_dir> <n_workers> <ev_subdir> [first_n_hours]
Per hour: fetch + extract hour-1 (prev), hour (cur), hour+1 (next) one at a time under a file lock, raw files deleted after extraction,
compute.py, extracts deleted. Stop: touch <data_dir>/STOP (no new hour starts). Status: <data_dir>/<ev_subdir>/hours_done.jsonl.
"""
import sys, os, json, subprocess, time, shutil, fcntl
from multiprocessing import Pool
import pandas as pd

D, S, NW, EVS = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
LIMIT = int(sys.argv[5]) if len(sys.argv) > 5 else None
ORDER = json.load(open(f"{D}/planned_hours.json"))["order"]
if LIMIT:
    ORDER = ORDER[:LIMIT]
RAW = f"{D}/raw/hours"; EX = f"{D}/extract"; EV = f"{D}/{EVS}"; LG = f"{D}/logs"
for p in (RAW, EX, EV, LG):
    os.makedirs(p, exist_ok=True)


def nxt(tag, k):
    return (pd.Timestamp(tag.replace("T", " ") + ":00") + pd.Timedelta(hours=k)).strftime("%Y-%m-%dT%H")


def run(cmd, log):
    with open(log, "a") as fh:
        fh.write(f"$ {' '.join(cmd)}\n"); fh.flush()
        return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode


def get(tag, mode, wd, log):
    """fetch under the lock (one download in flight), extract, delete raw. returns True when the extract exists"""
    out = f"{wd}/{tag}.{mode}.pkl"
    if os.path.exists(out):
        return True
    with open(f"{D}/dl.lock", "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        rc = run([f"{S}/fetch_hour.sh", tag, f"{wd}/raw", "open" if mode == "cur" else "noopen"], log)
        fcntl.flock(lk, fcntl.LOCK_UN)
    ok = False
    if rc == 0:
        rc2 = run(["python3", "-I", f"{S}/extract.py", f"{wd}/raw/{tag}", f"{D}/markets_base.parquet", out, mode], log)
        ok = rc2 == 0 and os.path.exists(out)
    shutil.rmtree(f"{wd}/raw/{tag}", ignore_errors=True)
    return ok


def hour(tag):
    if os.path.exists(f"{D}/STOP"):
        return {"tag": tag, "skipped": True}
    t_start = time.time()
    wd = f"{EX}/{tag}"; os.makedirs(wd, exist_ok=True)
    log = f"{LG}/{tag}.log"
    ok_cur = get(tag, "cur", wd, log)
    if not ok_cur:
        shutil.rmtree(wd, ignore_errors=True)
        rec = {"tag": tag, "failed": "cur", "seconds": round(time.time() - t_start, 1)}
        with open(f"{EV}/hours_done.jsonl", "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec
    ok_prev = get(nxt(tag, -1), "prev", wd, log)
    ok_next = get(nxt(tag, 1), "next", wd, log)
    args = ["python3", "-I", f"{S}/compute.py", f"{wd}/{tag}.cur.pkl", f"{wd}/{nxt(tag, -1)}.prev.pkl" if ok_prev else "-",
            f"{wd}/{nxt(tag, 1)}.next.pkl" if ok_next else "-", f"{D}/markets.parquet", f"{EV}/{tag}.parquet", f"{EV}/{tag}.json"]
    rc = -1
    for att in range(60):
        rc = run(args, log)
        if rc != 3:
            break
        run(["python3", "-I", f"{S}/merge_gamma.py", D], log)
        time.sleep(30)
    shutil.rmtree(wd, ignore_errors=True)
    rec = {"tag": tag, "rc": rc, "prev": ok_prev, "next": ok_next, "seconds": round(time.time() - t_start, 1),
           "finished_utc": time.strftime("%H:%M:%S", time.gmtime())}
    if rc != 0:
        rec["failed"] = "compute"
    with open(f"{EV}/hours_done.jsonl", "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


if __name__ == "__main__":
    done = set()
    p = f"{EV}/hours_done.jsonl"
    if os.path.exists(p):
        for l in open(p):
            r = json.loads(l)
            if not r.get("failed") and not r.get("skipped"):
                done.add(r["tag"])
    todo = [t for t in ORDER if t not in done]
    print("hours", len(ORDER), "todo", len(todo), flush=True)
    with Pool(NW) as pool:
        for r in pool.imap(hour, todo, chunksize=1):
            print(json.dumps(r), flush=True)
    print("driver finished", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
