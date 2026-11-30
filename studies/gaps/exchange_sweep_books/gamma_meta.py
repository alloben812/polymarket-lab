"""Gamma metadata for sample markets (protocol section 2, source c), 100 condition ids per request, about 2 requests/s.

usage: python3 -I gamma_meta.py <hours dir> [events|traded|all]
Appends to data/exchange_sweep_books/meta/gamma.jsonl (one line per market found) and gamma_tried.txt.
"""
import glob, json, os, subprocess, sys, time
import pyarrow.parquet as pq

D = "/home/user/polymarket-lab/data/exchange_sweep_books/meta"
os.makedirs(D, exist_ok=True)
OUT, TRIED = f"{D}/gamma.jsonl", f"{D}/gamma_tried.txt"
UA = "research-probe/1.0"


def get(cids, closed):
    q = "&".join("condition_ids=" + c for c in cids) + f"&limit={len(cids)}&closed={closed}&include_tag=true"
    for a in range(4):
        r = subprocess.run(["curl", "-s", "--compressed", "-A", UA, "--max-time", "60", "-w", "\n%{http_code}",
                            "https://gamma-api.polymarket.com/markets?" + q], capture_output=True, text=True)
        body, _, code = r.stdout.rpartition("\n")
        if code == "200":
            try:
                return json.loads(body)
            except Exception:
                pass
        if code in ("403", "429"):
            print("refused", code, "- stopping (final)", flush=True)
            sys.exit(2)
        time.sleep(3 + 5 * a)
    return []


def main():
    hdir, mode = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "events")
    want = []
    seen = set()
    def add(c):
        if c not in seen:
            seen.add(c); want.append(c)
    for f in sorted(glob.glob(f"{hdir}/*.ev.parquet")) + sorted(glob.glob(f"{hdir}/*.rt.parquet")):
        for c in pq.read_table(f, columns=["cid"])["cid"].to_pylist():
            add(c)
    if mode in ("traded", "all"):
        for f in sorted(glob.glob(f"{hdir}/*.mk.parquet")):
            t = pq.read_table(f, columns=["cid", "ntr"]).to_pydict()
            for c, n in zip(t["cid"], t["ntr"]):
                if n > 0 or mode == "all":
                    add(c)
    if mode == "all":
        for f in sorted(glob.glob(f"{hdir}/*.index.parquet")):
            for m in pq.read_table(f, columns=["market"])["market"].to_pylist():
                add("0x" + m.hex())
    tried = set(open(TRIED).read().split()) if os.path.exists(TRIED) else set()
    todo = [c for c in want if c not in tried]
    print("want", len(want), "todo", len(todo), flush=True)
    fo = open(OUT, "a"); ft = open(TRIED, "a")
    for i in range(0, len(todo), 100):
        chunk = todo[i:i + 100]
        found = {}
        for closed in ("true", "false"):
            rest = [c for c in chunk if c not in found]
            if not rest:
                break
            for m in get(rest, closed):
                c = m.get("conditionId")
                if not c:
                    continue
                evs = m.get("events") or []
                fs = m.get("feeSchedule") or {}
                found[c] = {"cid": c, "slug": m.get("slug"), "question": m.get("question"),
                            "event": evs[0].get("slug") if evs and isinstance(evs[0], dict) else None,
                            "smt": m.get("sportsMarketType"), "negRisk": m.get("negRisk"),
                            "tags": [t.get("slug") for t in (m.get("tags") or []) if isinstance(t, dict)],
                            "rate": fs.get("rate") if isinstance(fs, dict) else None, "feeType": m.get("feeType"),
                            "secondsDelay": m.get("secondsDelay"), "volumeNum": m.get("volumeNum")}
            time.sleep(0.4)
        for v in found.values():
            fo.write(json.dumps(v) + "\n")
        ft.write("\n".join(chunk) + "\n")
        fo.flush(); ft.flush()
        if (i // 100) % 20 == 0:
            print(i + len(chunk), "done, found", len(found), "in last chunk", flush=True)
    print("FINISHED", flush=True)


if __name__ == "__main__":
    main()
