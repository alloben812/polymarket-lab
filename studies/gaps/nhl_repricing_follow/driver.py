"""Main out-of-sample run: blocks of planned hours in sha1 order, 3 worker processes, each block hour by hour.
usage: python3 -I driver.py <data_dir> <study_dir> [n_workers]
Per hour: fetch_hour.sh -> extract.py -> raw deleted. Per block, after all extracts: compute.py hour by hour with
prev/next extracts; if the last hour still needs the next hour (exit or mid beyond it, market unresolved), that hour
is fetched and extracted too. Extracts are deleted when the block is done (event rows are kept in ev/).
Stop: touch <data_dir>/STOP (no new blocks are started). Progress: <data_dir>/blocks_done.jsonl.
"""
import sys, os, json, subprocess, time, shutil
from multiprocessing import Pool
import pandas as pd

D, S = sys.argv[1], sys.argv[2]
NW = int(sys.argv[3]) if len(sys.argv) > 3 else 3
PH = json.load(open(f"{D}/planned_hours.json"))
BLOCKS = PH["blocks_in_processing_order"]
RAW = f"{D}/raw/hours"; EX = f"{D}/extract"; EV = f"{D}/ev"; LG = f"{D}/logs"
for p in (RAW, EX, EV, LG):
    os.makedirs(p, exist_ok=True)


def nxt(tag, k=1):
    return (pd.Timestamp(tag.replace("T", " ") + ":00") + pd.Timedelta(hours=k)).strftime("%Y-%m-%dT%H")


def run(cmd, log):
    with open(log, "a") as fh:
        fh.write(f"$ {' '.join(cmd)}\n"); fh.flush()
        return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode


def get_hour(tag, log):
    ex = f"{EX}/{tag}.pkl"
    if os.path.exists(ex):
        return True
    rc = run([f"{S}/fetch_hour.sh", tag, RAW], log)
    ok = False
    if rc == 0:
        rc2 = run(["python3", "-I", f"{S}/extract.py", f"{RAW}/{tag}", f"{D}/meta_nhl.parquet", ex], log)
        ok = rc2 == 0 and os.path.exists(ex)
    shutil.rmtree(f"{RAW}/{tag}", ignore_errors=True)
    return ok


def block(bi):
    b = BLOCKS[bi]
    if os.path.exists(f"{D}/STOP"):
        return {"block": bi, "first": b[0], "skipped": True}
    t_start = time.time()
    log = f"{LG}/block_{bi:03d}_{b[0]}.log"
    failed = []
    for tag in b:
        if not get_hour(tag, log):
            failed.append(tag)
    extra = []
    for k, tag in enumerate(b):
        if tag in failed:
            continue
        prev = f"{EX}/{nxt(tag, -1)}.pkl" if k > 0 and nxt(tag, -1) not in failed else "-"
        nx = nxt(tag)
        nxp = f"{EX}/{nx}.pkl" if os.path.exists(f"{EX}/{nx}.pkl") else "-"
        args = ["python3", "-I", f"{S}/compute.py", f"{EX}/{tag}.pkl", prev, nxp, f"{D}/allgames.parquet",
                f"{EV}/{tag}.parquet", f"{EV}/{tag}.json"]
        run(args, log)
        try:
            js = json.load(open(f"{EV}/{tag}.json"))
        except Exception:
            failed.append(tag + ":compute"); continue
        if js.get("needs_next") and nxp == "-":
            if get_hour(nx, log):
                extra.append(nx)
                args[5] = f"{EX}/{nx}.pkl"
                run(args, log)
            else:
                failed.append(nx + ":next")
    for tag in b + extra:
        try:
            os.remove(f"{EX}/{tag}.pkl")
        except FileNotFoundError:
            pass
    rec = {"block": bi, "first": b[0], "hours": b, "extra": extra, "failed": failed,
           "seconds": round(time.time() - t_start, 1), "finished_utc": time.strftime("%H:%M:%S", time.gmtime())}
    with open(f"{D}/blocks_done.jsonl", "a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


if __name__ == "__main__":
    done = set()
    if os.path.exists(f"{D}/blocks_done.jsonl"):
        for l in open(f"{D}/blocks_done.jsonl"):
            r = json.loads(l)
            if not r.get("skipped"):
                done.add(r["block"])
    todo = [i for i in range(len(BLOCKS)) if i not in done]
    print("blocks", len(BLOCKS), "todo", len(todo), flush=True)
    with Pool(NW) as pool:
        for r in pool.imap(block, todo):
            print(json.dumps(r), flush=True)
    print("driver finished", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
