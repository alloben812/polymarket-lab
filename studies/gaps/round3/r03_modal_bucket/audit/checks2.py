"""Auditor: weather control sample order, cuts of v4 report (tier, month, halves)."""
import csv, hashlib, importlib.util, os, json
from collections import defaultdict
from datetime import datetime, timezone
A = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rc", os.path.join(A, "recompute.py"))
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)
c = list(csv.DictReader(open(os.path.join(rc.S, "candidates.csv"))))
for per in ("tune", "report"):
    w = [r for r in c if r["family"] == "weather-temp" and r["period"] == per]
    bad = sum(1 for r in w if hashlib.sha1(r["event"].encode()).hexdigest() != r["sha1"])
    first = {r["event"] for r in sorted(w, key=lambda r: hashlib.sha1(r["event"].encode()).hexdigest())[:300]}
    lad = {l["event"] for l in rc.ladders if l["family"] == "weather-temp" and l["period"] == per}
    print(per, "weather candidates", len(w), "sha1 bad", bad, "ladders==first300:", first == lad, len(first - lad), len(lad - first))
rows = rc.run("report", ("economics", "counters"), 4)
pl = sorted([r for r in rows if r["status"] == "placed"], key=lambda r: (r["T"], r["event"]))
tier = {l["event"]: l["tier"] for l in rc.ladders}
cuts = defaultdict(list)
for i, r in enumerate(pl):
    if r["family"] == "economics": cuts["tier" + tier[r["event"]]].append(r)
    cuts[datetime.fromtimestamp(r["P"], timezone.utc).strftime("%m")].append(r)
    cuts["half1" if i < len(pl) // 2 else "half2"].append(r)
for k, v in sorted(cuts.items()):
    s = rc.summ(v)
    print(k, s["n"], s["clusters"], round(s["D1"], 3), round(s["total"], 2), round(s["D2_p5"], 3))
