"""Main run of lead 2: hours in time order, one download in flight (prefetch of the next hour while the current one is
computed), raw files deleted after each hour. Resumable from <data>/hours.jsonl. Stop cleanly by creating <data>/STOP.
usage: python3 -I driver.py <data_dir> [max_hours]
"""
import sys, os, json, subprocess, shutil, time, datetime as dt

D = sys.argv[1]
MAXH = int(sys.argv[2]) if len(sys.argv) > 2 else 10**9
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = f"{D}/raw"
M = json.load(open(f"{D}/meta/markets.json"))
ALL = "politics|pop-culture|tech|finance|business|earnings|uncategorised|economy|world|geopolitics|elections|ai|science|esports|sports|sports\\.cfb"
EV = {e["slug"]: {t.get("slug") for t in (e.get("tags") or [])} for e in json.load(open(f"{D}/meta/events_raw.json"))}
SMALL = {"politics", "pop-culture", "tech", "finance", "business", "earnings", "uncategorised"}
GUESS = {}
for m in M:
    tg = EV.get(m["event"], set())
    g = set(SMALL)
    if tg & {"sports", "nfl", "ufc", "football", "nfl-mentions"}:
        g |= {"sports", "sports.cfb"}
    if "esports" in tg:
        g.add("esports")
    if tg & {"midterms", "elections"}:
        g.add("elections")
    if tg & {"fed", "fomc", "economy"}:
        g.add("economy")
    GUESS[m["cid"]] = g
carry = {}  # cid -> (hour, book)
for m in M:
    m["wa"] = int(m["start"] * 1000) - 6 * 3600 * 1000
    m["wb"] = int(m["start"] * 1000) - 300 * 1000
hours = sorted({h for m in M for h in range(m["wa"] // 3600000, m["wb"] // 3600000 + 1)})
state = {m["cid"]: {"0": "pending", "30": "pending"} for m in M}
catof = {}
done = set()
HJ = f"{D}/hours.jsonl"
if os.path.exists(HJ):
    for line in open(HJ):
        x = json.loads(line)
        done.add(x["hour"])
        for r in x.get("markets", []):
            if r.get("cats"):
                catof.setdefault(r["cid"], set()).update(r["cats"])
            for g, res in r["grids"].items():
                if res.get("status") not in ("pending", None):
                    state[r["cid"]][g] = res["status"]


def tag(h):
    return dt.datetime.fromtimestamp(h * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H")


def active(h):
    a, b = h * 3600000, h * 3600000 + 3599999
    act = []
    for m in M:
        if m["wa"] > b or m["wb"] < a:
            continue
        gr = {}
        for g in ("0", "30"):
            if state[m["cid"]][g] == "pending":
                gr[g] = [max(m["wa"], a) - a, min(m["wb"], b) - a]
        if gr:
            act.append(dict(cid=m["cid"], yes=m["yes"], no=m["no"], min_size=m["min_size"], grids=gr))
    return act


def cats_for(act):
    s = set()
    for x in act:
        s |= catof.get(x["cid"]) or GUESS[x["cid"]]
    return "|".join(sorted(c.replace(".", "\\.") for c in s))


def need_open(h, act, will=frozenset()):
    return any(not ((x["cid"] in carry and carry[x["cid"]][0] == h - 1) or x["cid"] in will) for x in act)


def start_fetch(h, act, will=frozenset()):
    t = tag(h)
    p = subprocess.Popen(["bash", f"{HERE}/fetch_hour.sh", t, RAW, cats_for(act), "open" if need_open(h, act, will) else "noopen"], stdout=subprocess.DEVNULL,
                         stderr=open(f"{D}/fetch.err", "a"))
    return p


todo = [h for h in hours if h not in done]
print("planned hours", len(hours), "done", len(done), "todo", len(todo), flush=True)
nproc = 0
pend = None  # (h, popen, t0)
i = 0
while i < len(todo) and nproc < MAXH:
    if os.path.exists(f"{D}/STOP"):
        print("STOP file", flush=True); break
    h = todo[i]
    act = active(h)
    if not act:
        with open(HJ, "a") as f:
            f.write(json.dumps({"hour": h, "tag": tag(h), "skipped": "no active market", "markets": []}) + "\n")
        done.add(h); i += 1; continue
    t0 = time.time()
    if pend and pend[0] == h:
        p = pend[1]
    else:
        p = start_fetch(h, act)
    rc = p.wait()
    for attempt in (1, 2, 3):
        if rc == 0:
            break
        print(tag(h), "download failed, retry", attempt, flush=True)
        time.sleep(20 * attempt)
        shutil.rmtree(f"{RAW}/{tag(h)}", ignore_errors=True)
        rc = subprocess.run(["bash", "-x", f"{HERE}/fetch_hour.sh", tag(h), RAW, cats_for(act), "open" if need_open(h, act) else "noopen"],
                            stdout=subprocess.DEVNULL, stderr=open(f"{D}/fetch_retry_{tag(h)}.err", "w")).returncode
    tf = time.time() - t0
    # prefetch the next hour that has active markets (superset: current pending state)
    pend = None
    j = i + 1
    while j < len(todo):
        a2 = active(todo[j])
        if a2:
            will = frozenset(x["cid"] for x in act) if todo[j] == h + 1 else frozenset()
            pend = (todo[j], start_fetch(todo[j], a2, will)); break
        j += 1
    hd = f"{RAW}/{tag(h)}"
    rec = {"hour": h, "tag": tag(h), "n_active": len(act), "cats": cats_for(act)}
    if rc != 0:
        rec.update(failed="download", markets=[])
        print(tag(h), "DOWNLOAD FAILED", flush=True)
    else:
        aj = f"{D}/work/active_{tag(h)}.json"; oj = f"{D}/work/out_{tag(h)}.json"
        os.makedirs(f"{D}/work", exist_ok=True)
        json.dump({"h0": h * 3600000, "markets": act}, open(aj, "w"))
        ci = f"{D}/work/carry_in.json"; co = f"{D}/work/carry_out.json"
        json.dump({x["cid"]: carry[x["cid"]][1] for x in act if x["cid"] in carry and carry[x["cid"]][0] == h - 1}, open(ci, "w"))
        t1 = time.time()
        r = subprocess.run(["python3", "-I", f"{HERE}/compute_hour.py", hd, aj, oj, ci, co], capture_output=True, text=True)
        tc = time.time() - t1
        if r.returncode != 0:
            rec.update(failed="compute", err=r.stderr[-800:], markets=[])
            print(tag(h), "COMPUTE FAILED", r.stderr[-300:], flush=True)
        else:
            o = json.load(open(oj))
            rec.update(files=o["files"], markets=o["markets"], t_fetch=round(tf, 1), t_comp=round(tc, 1))
            for x in o["markets"]:
                if x.get("cats"):
                    catof.setdefault(x["cid"], set()).update(x["cats"])
                for g, res in x["grids"].items():
                    if res.get("status") not in ("pending", None):
                        state[x["cid"]][g] = res["status"]
            for cid, b in json.load(open(co)).items():
                carry[cid] = (h, b)
            os.remove(aj); os.remove(oj)
        print(tag(h), "act", len(act), "fetch", round(tf, 1), "comp", round(tc, 1), r.stdout.strip()[-60:], flush=True)
    shutil.rmtree(hd, ignore_errors=True)
    with open(HJ, "a") as f:
        f.write(json.dumps(rec) + "\n")
    done.add(h); i += 1; nproc += 1
if pend:
    pend[1].wait()
    shutil.rmtree(f"{RAW}/{tag(pend[0])}", ignore_errors=True)
print("end", nproc, flush=True)
