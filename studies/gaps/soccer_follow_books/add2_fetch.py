"""Addendum 2 download + extract stage. Hours: the first 79 of planned_hours.json (as addendum 1), those with at least one D = 5 event.
usage: python3 -I add2_fetch.py <data_dir> <study_dir> <n_workers>
Archive rules: UA research-probe/1.0 (inside fetch_hour.sh), one download in flight machine-wide (the main run's lock file dl.lock), 429 -> 90 s pause
(inside fetch_hour.sh), 403 final, three polite attempts per file, no login, no key. Extracts are KEPT in <data_dir>/add2/extract/<tag>/ :
<tag>.cur.pkl (full hour, also used as the 'previous hour' when an order moment or its alive test reaches before the hour start)
<tag>/<next tag>.next.pkl (rows up to next hour start + 800 s, for exits). Stop: touch <data_dir>/add2/STOP.
"""
import sys, os, json, subprocess, time, shutil, fcntl
from multiprocessing import Pool
import pandas as pd

D, S, NW = sys.argv[1], sys.argv[2], int(sys.argv[3])
A = f"{D}/add2"
ORDER = json.load(open(f"{D}/planned_hours.json"))["order"][:79]
for p in (f"{A}/extract", f"{A}/logs"):
    os.makedirs(p, exist_ok=True)
H = 3600000


def nxt(tag, k):
    return (pd.Timestamp(tag.replace("T", " ") + ":00") + pd.Timedelta(hours=k)).strftime("%Y-%m-%dT%H")


def run(cmd, log):
    with open(log, "a") as fh:
        fh.write(f"$ {' '.join(cmd)}\n"); fh.flush()
        return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode


def get(tag, mode, host_tag, log):
    """mode cur: <A>/extract/<tag>/<tag>.cur.pkl ; mode next: <A>/extract/<host_tag>/<tag>.next.pkl"""
    wd = f"{A}/extract/{tag if mode == 'cur' else host_tag}"
    os.makedirs(wd, exist_ok=True)
    out = f"{wd}/{tag}.{mode}.pkl"
    cur_alt = f"{A}/extract/{tag}/{tag}.cur.pkl"
    if os.path.exists(out) or (mode == "next" and os.path.exists(cur_alt)):
        return True
    with open(f"{A}/extract/.tag_{tag}_{mode}.lock", "w") as tl:
        fcntl.flock(tl, fcntl.LOCK_EX)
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
    ev = pd.read_parquet(f"{D}/add1/events/{tag}.parquet")
    ev = ev[ev.D == 5]
    h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
    t0 = ev.t0_ms.to_numpy(); dl = ev.delay_ms.to_numpy()
    need_prev = bool((t0 - 120000 - 60000 - dl < h0).any())
    need_next = bool((t0 + 600000 + dl >= h0 + H).any())
    log = f"{A}/logs/{tag}.log"
    ok_cur = get(tag, "cur", tag, log)
    ok_prev = get(nxt(tag, -1), "cur", tag, log) if (ok_cur and need_prev) else False
    ok_next = get(nxt(tag, 1), "next", tag, log) if (ok_cur and need_next) else False
    rec = {"tag": tag, "events": int(len(ev)), "need_prev": need_prev, "need_next": need_next, "ok_cur": ok_cur, "ok_prev": ok_prev, "ok_next": ok_next}
    if not ok_cur or (need_next and not ok_next) or (need_prev and not ok_prev):
        rec["failed"] = "download"
    rec["seconds"] = round(time.time() - t_start, 1)
    rec["finished_utc"] = time.strftime("%H:%M:%S", time.gmtime())
    with open(f"{A}/fetch_done.jsonl", "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


if __name__ == "__main__":
    done = set()
    p = f"{A}/fetch_done.jsonl"
    if os.path.exists(p):
        for l in open(p):
            r = json.loads(l)
            if not r.get("failed") and not r.get("skipped"):
                done.add(r["tag"])
    todo = []
    for t in ORDER:
        if t in done:
            continue
        e = pd.read_parquet(f"{D}/add1/events/{t}.parquet", columns=["D"]) if os.path.exists(f"{D}/add1/events/{t}.parquet") else None
        if e is None or (e.D == 5).sum() == 0:
            continue
        todo.append(t)
    print("fetch start", time.strftime("%H:%M:%S", time.gmtime()), "todo", len(todo), flush=True)
    with Pool(NW) as pool:
        for r in pool.imap(hour, todo, chunksize=1):
            print(json.dumps(r), flush=True)
    print("fetch finished", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
