"""Re-run of the hour files hit by the event-table writer bug (CORRECTION.md). Uses sweep.process_file and the fixed
writer of sweep.py unchanged; only the listed (hour, category) files are downloaded again.

usage: python3 -I refix.py <jobs.json> <log dir>
jobs.json: [{"tag": "2026-11-25T10", "cats": ["sports", "crypto"], "outdir": ".../hours_fix", "listed": [file names]}]
Two download threads (one curl each, at most 2 downloads at a time), two processing workers. Raw files go to
data/exchange_sweep_books/raw/fix/<tag>/ and are deleted right after processing. Outputs: <outdir>/<tag>.<cat>.*.parquet
and <outdir>/<tag>.done.json. A job whose done.json exists is skipped (restartable).
"""
import json, os, re, subprocess, sys, time, threading, queue
import multiprocessing as mp

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = "/home/user/polymarket-lab"
D = f"{ROOT}/data/exchange_sweep_books"
DS = "https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1"
UA = "research-probe/1.0"
RAW = f"{D}/raw/fix"

state = {"slots": 2, "last429": 0.0}
lock = threading.Lock()
active = [0]


def log(msg, lf):
    with lock:
        lf.write(time.strftime("%H:%M:%S ") + msg + "\n"); lf.flush()


def curl(url, path, lf):
    for a in range(6):
        # concurrency: 2 slots normally, 1 after a 429
        while True:
            with lock:
                if active[0] < state["slots"]:
                    active[0] += 1; break
            time.sleep(1)
        try:
            hdr = path + ".hdr"
            r = subprocess.run(["curl", "-s", "-L", "-A", UA, "--max-time", "900", "-D", hdr, "-o", path,
                                "-w", "%{http_code}", url], capture_output=True, text=True)
        finally:
            with lock:
                active[0] -= 1
        code = r.stdout.strip()[-3:]
        ra = 0
        try:
            for line in open(hdr, errors="ignore"):
                if line.lower().startswith("retry-after:"):
                    ra = int(re.sub(r"\D", "", line) or 0)
            os.remove(hdr)
        except OSError:
            pass
        if r.returncode == 0 and code == "200" and os.path.exists(path) and os.path.getsize(path) > 0:
            return True
        if code == "403":
            log(f"403 FINAL {url}", lf); return False
        if code == "429":
            w = max(60, ra)
            with lock:
                state["slots"] = 1; state["last429"] = time.time()
            log(f"429 on {url}: waiting {w}s, download slots -> 1", lf)
            time.sleep(w); continue
        log(f"retry {a} code={code} rc={r.returncode} {url}", lf)
        time.sleep(5 + 10 * a)
    return False


def work(job, tmp):
    """processing worker: same code path as sweep.do_hour after the downloads"""
    import pyarrow.parquet as pq, pyarrow as pa
    import sweep
    tag = job["tag"]; outd = job["outdir"]; os.makedirs(outd, exist_ok=True)
    import datetime as dt
    h0 = int(dt.datetime.strptime(tag, "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc).timestamp()) * 1000
    t1 = time.time()
    OS = sweep.OpenState(f"{tmp}/open.parquet")
    os.remove(f"{tmp}/open.parquet")
    summary = {"tag": tag, "files": [], "listed": job["listed"], "refix_cats": job["cats"]}
    for cat, fns in job["bycat"].items():
        raws = [f"{tmp}/{fn}" for fn in sorted(fns)]
        fn = "+".join(sorted(fns))
        try:
            ev, rt, mk, res = sweep.process_file(raws, cat, h0, OS, None, None)
        except Exception as ex:
            import traceback; traceback.print_exc()
            summary["files"].append({"file": fn, "error": repr(ex)})
            for r_ in raws:
                os.remove(r_)
            continue
        for r_ in raws:
            os.remove(r_)
        res["file"] = fn
        base = f"{outd}/{tag}.{cat}"
        if ev:
            pq.write_table(sweep.rows_to_table(ev, sweep.EV_SCHEMA), base + ".ev.parquet")
        if rt:
            pq.write_table(sweep.rows_to_table(rt, sweep.RT_SCHEMA), base + ".rt.parquet")
        pq.write_table(pa.table({"cid": list(mk.keys()), "ntr": [v[0] for v in mk.values()], "usd": [v[1] for v in mk.values()],
                                 "canon": [v[2] for v in mk.values()], "resv": [v[3] for v in mk.values()]}), base + ".mk.parquet")
        nmr = res.pop("new_markets", [])
        if nmr:
            pq.write_table(sweep.rows_to_table(nmr, sweep.NM_SCHEMA), base + ".nm.parquet")
        summary["files"].append(res)
    for f in os.listdir(tmp):
        os.remove(f"{tmp}/{f}")
    os.rmdir(tmp)
    json.dump(summary, open(f"{outd}/{tag}.done.json", "w"))
    return tag, round(time.time() - t1, 1), [(r.get("cat"), r.get("events"), r.get("error")) for r in summary["files"]]


def main():
    jobs = json.load(open(sys.argv[1])); logd = sys.argv[2]; os.makedirs(logd, exist_ok=True); os.makedirs(RAW, exist_ok=True)
    lf = open(f"{logd}/refix.log", "a")
    todo = [j for j in jobs if not os.path.exists(f"{j['outdir']}/{j['tag']}.done.json")]
    log(f"jobs {len(jobs)}, to do {len(todo)}", lf)
    for j in todo:
        bycat = {}
        for fn in j["listed"]:
            cat = re.sub(r"\.p\d+$", "", fn[len(j["tag"]) + 1:-len(".parquet")])
            if cat in j["cats"]:
                bycat.setdefault(cat, []).append(fn)
        j["bycat"] = bycat
    ready = queue.Queue(maxsize=1)       # downloaded hours waiting for a worker (bounds disk use)
    jq = queue.Queue()
    for j in todo:
        jq.put(j)
    failed = []

    def downloader():
        while True:
            try:
                j = jq.get_nowait()
            except queue.Empty:
                return
            tag = j["tag"]; day, hh = tag[:10], tag[11:13]
            tmp = f"{RAW}/{tag}.{os.path.basename(j['outdir'])}"; os.makedirs(tmp, exist_ok=True)
            ok = curl(f"{DS}/{day}/{hh}/{tag}.opening_state.parquet", f"{tmp}/open.parquet", lf)
            for cat, fns in j["bycat"].items():
                for fn in sorted(fns):
                    if ok:
                        ok = curl(f"{DS}/{day}/{hh}/{fn}", f"{tmp}/{fn}", lf)
            if not ok:
                log(f"DOWNLOAD FAILED {tag}", lf); failed.append(tag)
                for f in os.listdir(tmp):
                    os.remove(f"{tmp}/{f}")
                os.rmdir(tmp); continue
            ready.put((j, tmp))

    ths = [threading.Thread(target=downloader, daemon=True) for _ in range(2)]
    for t in ths:
        t.start()
    ctx = mp.get_context("spawn")
    with ctx.Pool(2) as pool:
        pend = []
        while True:
            alive = any(t.is_alive() for t in ths)
            try:
                j, tmp = ready.get(timeout=2)
                pend.append(pool.apply_async(work, (j, tmp)))
            except queue.Empty:
                pass
            for p in [p for p in pend if p.ready()]:
                pend.remove(p)
                try:
                    log("DONE " + json.dumps(p.get()), lf)
                except Exception as ex:
                    log(f"WORKER ERROR {ex!r}", lf)
            # at most 2 hours in the workers and 1 waiting, so raw files do not pile up
            while len(pend) >= 2:
                time.sleep(1)
                for p in [p for p in pend if p.ready()]:
                    pend.remove(p)
                    try:
                        log("DONE " + json.dumps(p.get()), lf)
                    except Exception as ex:
                        log(f"WORKER ERROR {ex!r}", lf)
            if not alive and ready.empty() and not pend:
                break
    log(f"ALLDONE failed={failed}", lf)


if __name__ == "__main__":
    main()
