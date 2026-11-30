"""Addendum 1 hour loop. The per-hour extracts of the main run are not on disk any more (deleted after compute, see NOTES_ADDENDUM_1.md),
so every hour with at least one D = 5 event of the main run is downloaded again (archive rules: UA research-probe/1.0, one download in
flight machine-wide via the main run's lock file, 429 -> pause 90 s, 403 final), extracted with extract.py, computed with add1_compute.py.
usage: python3 -I add1_driver.py <data_dir> <study_dir> <n_workers> [keep_tags comma list]
Hours: the first 79 of planned_hours.json order (the hours of the main results.md). prev hour only when an alive test reaches into it, next hour
only when an order or exit moment reaches into it. Stop: touch <data_dir>/add1/STOP.
"""
import sys, os, json, subprocess, time, shutil, fcntl, glob
from multiprocessing import Pool
import pandas as pd

D, S, NW = sys.argv[1], sys.argv[2], int(sys.argv[3])
KEEP = set(sys.argv[4].split(",")) if len(sys.argv) > 4 and sys.argv[4] else set()
A = f"{D}/add1"
ORDER = json.load(open(f"{D}/planned_hours.json"))["order"][:79]
for p in (f"{A}/extract", f"{A}/rows", f"{A}/events", f"{A}/logs"):
    os.makedirs(p, exist_ok=True)
H = 3600000


def nxt(tag, k):
    return (pd.Timestamp(tag.replace("T", " ") + ":00") + pd.Timedelta(hours=k)).strftime("%Y-%m-%dT%H")


def run(cmd, log):
    with open(log, "a") as fh:
        fh.write(f"$ {' '.join(cmd)}\n"); fh.flush()
        return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode


def get(tag, mode, wd, log):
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
    if os.path.exists(f"{A}/STOP"):
        return {"tag": tag, "skipped": True}
    t_start = time.time()
    ev = pd.read_parquet(f"{D}/ev/{tag}.parquet")
    ev = ev[ev.D == 5]
    h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
    ev.to_parquet(f"{A}/events/{tag}.parquet", index=False)
    t0 = ev.t0_ms.to_numpy(); dl = ev.delay_ms.to_numpy()
    need_prev = bool((t0 + 5000 + dl - 60000 < h0).any())
    need_next = bool((t0 + 600000 + dl >= h0 + H).any() or (t0 + 120000 + dl >= h0 + H).any())
    wd = f"{A}/extract/{tag}"; os.makedirs(wd, exist_ok=True)
    log = f"{A}/logs/{tag}.log"
    ok_cur = get(tag, "cur", wd, log)
    ok_prev = get(nxt(tag, -1), "prev", wd, log) if (ok_cur and need_prev) else False
    ok_next = get(nxt(tag, 1), "next", wd, log) if (ok_cur and need_next) else False
    rec = {"tag": tag, "events": int(len(ev)), "need_prev": need_prev, "need_next": need_next, "prev": ok_prev, "next": ok_next}
    if not ok_cur or (need_next and not ok_next) or (need_prev and not ok_prev):
        rec["failed"] = "download"
        # an hour that could not be fetched: the events of the hour are dropped and counted
        shutil.rmtree(wd, ignore_errors=True)
    else:
        args = ["python3", "-I", f"{S}/add1_compute.py", f"{wd}/{tag}.cur.pkl", f"{wd}/{nxt(tag, -1)}.prev.pkl" if ok_prev else "-",
                f"{wd}/{nxt(tag, 1)}.next.pkl" if ok_next else "-", f"{D}/markets.parquet", f"{A}/events/{tag}.parquet",
                f"{A}/rows/{tag}.parquet", f"{A}/rows/{tag}.json"]
        rc = run(args, log)
        rec["rc"] = rc
        if rc != 0:
            rec["failed"] = "compute"
        if tag not in KEEP and rc == 0:
            shutil.rmtree(wd, ignore_errors=True)
    rec["seconds"] = round(time.time() - t_start, 1)
    rec["finished_utc"] = time.strftime("%H:%M:%S", time.gmtime())
    with open(f"{A}/hours_done.jsonl", "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


if __name__ == "__main__":
    done = set()
    p = f"{A}/hours_done.jsonl"
    if os.path.exists(p):
        for l in open(p):
            r = json.loads(l)
            if not r.get("failed") and not r.get("skipped"):
                done.add(r["tag"])
    have = set(os.path.basename(f)[:-8] for f in glob.glob(f"{D}/ev/*.parquet"))
    evcount = {}
    todo = []
    for t in ORDER:
        if t in done or t not in have:
            continue
        e = pd.read_parquet(f"{D}/ev/{t}.parquet", columns=["D"])
        if (e.D == 5).sum() == 0:
            continue
        todo.append(t)
    print("hours", len(ORDER), "todo (with D=5 events)", len(todo), flush=True)
    with Pool(NW) as pool:
        for r in pool.imap(hour, todo, chunksize=1):
            print(json.dumps(r), flush=True)
    print("driver finished", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
