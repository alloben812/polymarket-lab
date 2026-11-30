"""For each new 8-K seen in feeds.jsonl (Atom), poll its CIK directory index.json every 15 s until the accession
folder appears (max 15 min). Logs data/gaps_earnings/live/dir_probe.jsonl. Readability measurement only."""
import json, re, time, urllib.request
from pathlib import Path
UA = "pmlab-research contact@example.org"
F = Path("/home/user/polymarket-lab/data/gaps_earnings/live/feeds.jsonl")
OUT = Path("/home/user/polymarket-lab/data/gaps_earnings/live/dir_probe.jsonl")
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=20) as r:
        return r.read()
pend = {}
done = set()
t_end = time.time() + 70 * 60
while time.time() < t_end:
    for l in open(F):
        r = json.loads(l)
        if r.get("src") == "edgar_atom" and not r.get("baseline") and r.get("acc_ts") and r["acc"] not in done and r["acc"] not in pend:
            m = re.search(r"\((\d{10})\)", r.get("title", ""))
            if m:
                pend[r["acc"]] = (int(m.group(1)), r["acc_ts"], r["seen"])
    for acc, (cik, ts, seen) in list(pend.items()):
        try:
            d = json.loads(get(f"https://www.sec.gov/Archives/edgar/data/{cik}/index.json"))
            names = {x["name"] for x in d["directory"]["item"]}
            ok = acc.replace("-", "") in names
        except Exception as e:
            ok = None
        now = time.time()
        if ok or now - ts > 900:
            with open(OUT, "a") as f:
                f.write(json.dumps({"acc": acc, "acc_ts": ts, "atom_seen": seen, "dir_seen": now if ok else None,
                                    "dir_minus_acc": round(now - ts, 1) if ok else None}) + "\n")
            done.add(acc); pend.pop(acc)
        time.sleep(0.3)
    time.sleep(15)
