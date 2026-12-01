"""Cross-check (not deciding): CLOB print vs data-api v2 prices-history print for 30 report-period Yes tokens (first 30 by sha1 of the token
among tokens with at least one CLOB point in the window), at T for H = 24 h and 6 h. Terminal points (resolution_seconds 0) are dropped."""
import csv, hashlib, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from net import request, DATA
from lib import *
from engine import print_at

lad = {r["event"]: r for r in csv.DictReader(open(HERE / "ladders.csv")) if r["status"] == "ladder" and r["period"] == "report" and r["family"] != "weather-temp"}
toks = []
for line in open(DATA / "ph" / "points.jsonl"):
    d = json.loads(line)
    if d["event"] in lad and d["pts"]:
        toks.append(d)
toks.sort(key=lambda d: hashlib.sha1(d["tok"].encode()).hexdigest())
rows = []
for d in toks[:30]:
    P = d["P"]
    r = request(f"https://data-api.polymarket.com/v2/prices-history?token_id={d['tok']}&start={P-28*3600}&end={P-6*3600}&bucket_seconds=1800")
    pts = [[x["timestamp"], x["price"]] for x in r.get("data", []) if x.get("resolution_seconds", 1) != 0]
    for H in (24, 6):
        T = P - H * 3600
        a, b = print_at(d["pts"], T), print_at(pts, T)
        rows.append({"event": d["event"], "H": H, "clob": a, "data_api": b, "diff": (None if a is None or b is None else round(a - b, 4))})
with open(HERE / "out" / "crosscheck_prices.csv", "w", newline="") as f:
    w = csv.DictWriter(f, ["event", "H", "clob", "data_api", "diff"]); w.writeheader(); w.writerows(rows)
both = [x for x in rows if x["diff"] is not None]
print("pairs", len(rows), "both", len(both), "|diff|<=0.01", sum(1 for x in both if abs(x["diff"]) <= 0.01), "clob only", sum(1 for x in rows if x["clob"] is not None and x["data_api"] is None))
