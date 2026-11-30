"""Main run of lead 1: archive hours in sha1(tag) order, one download in flight, 2 processing workers.
usage: python3 -I driver.py <data_dir> <n_hours_max>
Per hour: fetch_hour.sh -> hour_markets.py -> extract.py -> compute.py -> raw deleted. Status lines in
<data_dir>/logs/status.jsonl. Resumable: hours with a status line are skipped. Create <data_dir>/STOP to stop
after the hours in progress."""
import json, os, queue, subprocess, sys, threading, time, shutil
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hours import ordered_tags

D = sys.argv[1]; NMAX = int(sys.argv[2])
RAW, EXT, DEC, LOG = (os.path.join(D, x) for x in ("raw", "ext", "dec", "logs"))
NPZ = os.path.join(D, "btc1s.npz") + "," + os.path.join(D, "btc1s_1130.npz")
ST = os.path.join(LOG, "status.jsonl")
done = set()
if os.path.exists(ST):
    for l in open(ST):
        r = json.loads(l)
        if r.get("ok") or r.get("why") == "not_in_archive":
            done.add(r["tag"])
tags = [t for t in ordered_tags()[:NMAX] if t not in done]
lock = threading.Lock()
q = queue.Queue(maxsize=2)


def status(rec):
    with lock:
        with open(ST, "a") as fh:
            fh.write(json.dumps(rec) + "\n")


def stop():
    return os.path.exists(os.path.join(D, "STOP"))


def downloader():
    for t in tags:
        if stop():
            break
        t0 = time.time()
        r = subprocess.run(["bash", os.path.join(HERE, "fetch_hour.sh"), t, RAW], capture_output=True, text=True)
        dt = time.time() - t0
        if r.returncode != 0:
            shutil.rmtree(os.path.join(RAW, t), ignore_errors=True)
            status({"tag": t, "ok": False, "why": "not_in_archive" if r.returncode == 3 else "download_failed",
                    "err": r.stderr[-500:], "dl_s": round(dt, 1), "at": time.time()})
            continue
        q.put((t, dt))
    for _ in range(2):
        q.put(None)


def worker():
    while True:
        it = q.get()
        if it is None:
            return
        t, dl = it
        t0 = time.time()
        rd = os.path.join(RAW, t)
        mkj = os.path.join(EXT, f"{t}.mk.json"); pk = os.path.join(EXT, f"{t}.pkl"); out = os.path.join(DEC, f"{t}.json")
        try:
            cids = subprocess.run(["python3", "-I", os.path.join(HERE, "hour_markets.py"), os.path.join(D, "markets.jsonl"),
                                   t, mkj], capture_output=True, text=True, check=True).stdout.strip()
            r1 = subprocess.run(["python3", "-I", os.path.join(HERE, "extract.py"), rd, cids or "0x00", pk],
                                capture_output=True, text=True)
            shutil.rmtree(rd, ignore_errors=True)
            if r1.returncode != 0:
                raise RuntimeError("extract: " + r1.stderr[-800:])
            r2 = subprocess.run(["python3", "-I", os.path.join(HERE, "compute.py"), pk, mkj, NPZ, out],
                                capture_output=True, text=True)
            try:
                os.remove(pk)  # extracts are 80-330 MB an hour; only the decision files are kept (disk cap 6 GB)
            except FileNotFoundError:
                pass
            if r2.returncode != 0:
                raise RuntimeError("compute: " + r2.stderr[-800:])
            status({"tag": t, "ok": True, "dl_s": round(dl, 1), "proc_s": round(time.time() - t0, 1),
                    "msg": (r1.stdout.strip() + " | " + r2.stdout.strip())[-600:], "at": time.time()})
        except Exception as e:  # noqa
            shutil.rmtree(rd, ignore_errors=True)
            for f in (pk, pk + ".tmp"):
                if os.path.exists(f):
                    os.remove(f)
            status({"tag": t, "ok": False, "why": "process_failed", "err": str(e)[-800:], "at": time.time()})


th = [threading.Thread(target=downloader)] + [threading.Thread(target=worker) for _ in range(2)]
for x in th:
    x.start()
for x in th:
    x.join()
print("driver done", flush=True)
