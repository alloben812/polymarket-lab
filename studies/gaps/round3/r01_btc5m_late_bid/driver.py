"""R3-01 main run: the 40 hour tags (ranks 434-473), one process, one hour after the other; fetch -> markets -> extract3 -> sim.
usage: python3 -I driver.py <data_dir>. Status lines in <data_dir>/logs/status.jsonl; resumable (hours with ok status skipped).
Stops fetching when <data_dir>/STOP exists or when the wall-clock deadline (epoch seconds in <data_dir>/DEADLINE) is passed."""
import json, os, subprocess, sys, time, shutil, resource
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hours import ordered_tags
D = sys.argv[1]
RAW, EXT, DEC, LOG = (os.path.join(D, x) for x in ("raw", "ext", "dec", "logs"))
REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))
LEAD = os.path.join(REPO, "data", "leads_archive_replay", "lead1")
NPZ = LEAD + "/btc1s.npz," + LEAD + "/btc1s_1130.npz"
ST = os.path.join(LOG, "status.jsonl")
SKIP = {"2026-11-30T20": "no Binance closes on disk after 2026-11-30 19:09:59 (NOTES_IMPL, sample section)"}
done = set()
if os.path.exists(ST):
    for l in open(ST):
        r = json.loads(l)
        if r.get("ok") or r.get("why") in ("not_in_archive", "no_binance"):
            done.add(r["tag"])
tags = ordered_tags()[433:473]
deadline = float(open(os.path.join(D, "DEADLINE")).read()) if os.path.exists(os.path.join(D, "DEADLINE")) else 1e18


def status(rec):
    with open(ST, "a") as fh:
        fh.write(json.dumps(rec) + "\n")


for t in tags:
    if t in done:
        continue
    if os.path.exists(os.path.join(D, "STOP")) or time.time() > deadline:
        status({"tag": t, "ok": False, "why": "not_reached_time_or_stop", "at": time.time()}); continue
    if t in SKIP:
        status({"tag": t, "ok": False, "why": "no_binance", "err": SKIP[t], "at": time.time()}); continue
    t_start = time.time()
    rd = os.path.join(RAW, t)
    out = os.path.join(DEC, f"{t}.json"); mkj = os.path.join(EXT, f"{t}.mk.json"); pk = os.path.join(EXT, f"{t}.pkl")
    try:
        if not os.path.exists(out):
            if not os.path.isdir(rd) or not any(f.endswith(".parquet") for f in os.listdir(rd)):
                r = subprocess.run(["bash", os.path.join(HERE, "fetch_hour.sh"), t, RAW], capture_output=True, text=True)
                if r.returncode != 0:
                    shutil.rmtree(rd, ignore_errors=True)
                    status({"tag": t, "ok": False, "why": "not_in_archive" if r.returncode == 3 else "download_failed",
                            "err": r.stderr[-500:], "at": time.time()}); continue
            dl = time.time() - t_start
            cids = subprocess.run(["python3", "-I", os.path.join(HERE, "hour_markets.py"), LEAD + "/markets.jsonl", t, mkj],
                                  capture_output=True, text=True, check=True).stdout.strip()
            r1 = subprocess.run(["python3", "-I", os.path.join(HERE, "extract3.py"), rd, cids or "0x00", pk], capture_output=True, text=True)
            hosts = open(os.path.join(rd, "hosts.txt")).read().split() if os.path.exists(os.path.join(rd, "hosts.txt")) else []
            files = sorted(os.listdir(rd)) if os.path.isdir(rd) else []
            shutil.rmtree(rd, ignore_errors=True)
            if r1.returncode != 0:
                raise RuntimeError("extract: " + r1.stderr[-800:])
            r2 = subprocess.run(["python3", "-I", os.path.join(HERE, "sim.py"), pk, mkj, NPZ, out], capture_output=True, text=True)
            if os.path.exists(pk):
                os.remove(pk)
            if r2.returncode != 0:
                raise RuntimeError("sim: " + r2.stderr[-800:])
            status({"tag": t, "ok": True, "dl_s": round(dl, 1), "total_s": round(time.time() - t_start, 1), "hosts": sorted(set(hosts)),
                    "files": files, "msg": (r1.stdout.strip() + " | " + r2.stdout.strip())[-700:],
                    "maxrss_mb_children": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024, "at": time.time()})
        else:
            status({"tag": t, "ok": True, "note": "processed before the driver started (first hour)", "at": time.time()})
    except Exception as e:  # noqa
        shutil.rmtree(rd, ignore_errors=True)
        for f_ in (pk, pk + ".tmp"):
            if os.path.exists(f_):
                os.remove(f_)
        status({"tag": t, "ok": False, "why": "process_failed", "err": str(e)[-800:], "at": time.time()})
print("driver done", flush=True)
