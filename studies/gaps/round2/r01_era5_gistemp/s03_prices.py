"""Step 3: CLOB prices-history of every Yes token, windowed so that nothing after the entry time is requested."""
import sys, json, csv, os, datetime as dt
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r01_era5_gistemp")
import common as C
H = "https://clob.polymarket.com/prices-history"
def entry_ts(year, month):
    y, m = (year + 1, 1) if month == 12 else (year, month + 1)
    return int(dt.datetime(y, m, 7, 12, 0, 0, tzinfo=dt.timezone.utc).timestamp())
rows = list(csv.DictReader(open(C.DATA + "/ladders.csv")))
PATH = C.DATA + "/prices.jsonl"
done = set()
if os.path.exists(PATH):
    for l in open(PATH):
        done.add(json.loads(l)["cid"])
with open(PATH, "a") as f:
    for i, r in enumerate(rows):
        if r["cid"] in done: continue
        te = entry_ts(int(r["year"]), int(r["month"]))
        out = {"cid": r["cid"], "entry": te, "fid": None, "pts": []}
        for fid, days in [(60, 10), (720, 30)]:
            try:
                d = C.get(H, {"market": r["yes_token"], "startTs": te - days * 86400, "endTs": te, "fidelity": fid})
            except Exception as ex:
                out["err"] = repr(ex)[:200]; continue
            pts = [[p["t"], p["p"]] for p in d.get("history", []) if p["t"] <= te]
            if pts:
                out["fid"] = fid; out["pts"] = pts; out.pop("err", None); break
        f.write(json.dumps(out) + "\n"); f.flush()
        if i % 20 == 0: print(i, r["event"], r["bucket"], out["fid"], len(out["pts"]), flush=True)
print("done")
