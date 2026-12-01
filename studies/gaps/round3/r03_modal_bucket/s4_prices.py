"""Step 4: prices-history for the Yes token of every bucket of every ladder (CLOB POST /batch-prices-history, fidelity 30 min,
window [P - 28 h, P - 6 h], up to 20 tokens per request, ladders with the same P are batched together). Order: tune economics+counters,
report economics+counters, tune weather, report weather. Raw points are written to data/r03_modal_bucket/ph/points.jsonl
(one line per token: event, P, token, [[t, p], ...]); resumable. No outcome is touched here."""
import csv, json, sys, collections
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from net import request, DATA
from lib import *

CLOB = "https://clob.polymarket.com"
OUT = DATA / "ph" / "points.jsonl"


def main():
    lad = [r for r in csv.DictReader(open(HERE / "ladders.csv")) if r["status"] == "ladder"]
    mk = collections.defaultdict(list)
    for m in csv.DictReader(open(HERE / "markets.csv")):
        mk[m["event"]].append(m)
    done = set()
    if OUT.exists():
        for line in open(OUT):
            try:
                done.add(json.loads(line)["tok"] + "|" + str(json.loads(line)["P"]))
            except Exception:
                pass
    rank = lambda r: (0 if r["family"] != "weather-temp" else 1, r["period"] != "tune", r["family"], int(r["P"]))
    lad.sort(key=rank)
    groups = []  # (key, P, [(event, tok)])
    cur = {}
    for r in lad:
        key = (r["family"] == "weather-temp", r["period"])
        for m in mk[r["event"]]:
            if m["yes_token"]:
                cur.setdefault((key, int(r["P"])), []).append((r["event"], m["yes_token"]))
    glist = sorted(cur.items(), key=lambda kv: (kv[0][0][0], kv[0][0][1] != "tune", kv[0][1]))
    nreq = sum((len(v) + 19) // 20 for k, v in glist)
    print("groups", len(glist), "requests", nreq, flush=True)
    n = 0
    for (key, P), toks in glist:
        toks = [t for t in toks if t[1] + "|" + str(P) not in done]
        for i in range(0, len(toks), 20):
            chunk = toks[i:i + 20]
            body = {"markets": [t for _, t in chunk], "start_ts": P - 28 * 3600, "end_ts": P - 6 * 3600, "fidelity": 30}
            r = request(f"{CLOB}/batch-prices-history", data=body)
            h = r.get("history") or {}
            with open(OUT, "a") as f:
                for ev, tok in chunk:
                    pts = [[int(x["t"]), float(x["p"])] for x in (h.get(tok) or [])]
                    f.write(json.dumps({"event": ev, "P": P, "tok": tok, "pts": pts}) + "\n")
            n += 1
            if n % 20 == 0:
                print(n, "of", nreq, "period", key, flush=True)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
