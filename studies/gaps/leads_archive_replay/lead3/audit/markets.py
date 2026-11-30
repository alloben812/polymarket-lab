"""Audit market list from own gamma pulls. usage: python3 -I markets.py <out.parquet> <events.jsonl.gz> ...
Classes (rules file, lead 3): above = event <asset>-above-on-<month>-<d>-<yyyy> (no hour suffix); between = event
<asset>-price-on-<month>-<d>-<yyyy>; reach/dip = event what-price-will-<asset>-hit-on-<date> (one date); daily Up/Down =
event <asset>-up-or-down-on-<date> or <asset>-updown-1d-<ts> with a 24 h window. Requires fee rate 0.01 in gamma
(checked, stored) and a crypto tag. No outcome used for selection (outcome stored for scoring only)."""
import sys, json, gzip, re, pyarrow as pa, pyarrow.parquet as pq, datetime as dt
def ms(s):
    if not s: return None
    s = s.replace(" ", "T").replace("+00", "+00:00") if "+00" in s and "+00:00" not in s else s.replace(" ", "T")
    return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp() * 1000)
M = re.compile(r"^(?P<a>[a-z]+)-(?:(?P<c1>above)-on|(?P<c2>price)-on|(?P<c4>up-or-down)-on)-[a-z]+-\d+-\d{4}$")
H = re.compile(r"^what-price-will-(?P<a>[a-z]+)-hit-on-[a-z]+-\d+(-\d{4})?$")
U = re.compile(r"^(?P<a>[a-z]+)-updown-1d-\d+$")
rows = {k: [] for k in ["cid", "slug", "event", "cls", "asset", "tok_yes", "tok_no", "end_ms", "close_ms", "start_ms",
                        "won_yes", "minsize", "fee_rate"]}
seen = set()
for f in sys.argv[2:]:
    for l in gzip.open(f, "rt"):
        e = json.loads(l); s = e["slug"]; tags = {t["slug"] for t in e.get("tags", [])}
        m = M.match(s); h = H.match(s); u = U.match(s)
        if not (m or h or u): continue
        if not ({"crypto", "crypto-prices"} & tags): continue
        for mk in e.get("markets", []):
            if mk["conditionId"] in seen: continue
            if m: cls = "above" if m["c1"] else "between" if m["c2"] else "updown"; a = m["a"]
            elif h: cls = "dip" if "dip" in mk["slug"] else "reach"; a = h["a"]
            else: cls = "updown"; a = u["a"]
            end = ms(mk.get("endDate")); st = ms(mk.get("eventStartTime") or e.get("startTime") or None)
            if cls == "updown":
                st2 = ms(mk.get("eventStartTime")) if mk.get("eventStartTime") else None
                if st2 is not None and abs(end - st2 - 86400000) > 60000: continue
            op = json.loads(mk.get("outcomePrices") or "[]"); toks = json.loads(mk.get("clobTokenIds") or "[]")
            outs = json.loads(mk.get("outcomes") or "[]")
            if len(toks) != 2: continue
            wy = None
            if op and set(op) <= {"0", "1"} and op != ["0", "0"]: wy = 1 if op[0] == "1" else 0
            seen.add(mk["conditionId"])
            for k, v in zip(rows, [mk["conditionId"], mk["slug"], s, cls, a, toks[0], toks[1], end, ms(mk.get("closedTime")),
                                   st, wy, float(mk.get("orderMinSize") or 5), (mk.get("feeSchedule") or {}).get("rate")]):
                rows[k].append(v)
sch = pa.schema([("cid", pa.string()), ("slug", pa.string()), ("event", pa.string()), ("cls", pa.string()),
                 ("asset", pa.string()), ("tok_yes", pa.string()), ("tok_no", pa.string()), ("end_ms", pa.int64()),
                 ("close_ms", pa.int64()), ("start_ms", pa.int64()), ("won_yes", pa.int64()), ("minsize", pa.float64()),
                 ("fee_rate", pa.float64())])
pq.write_table(pa.table(rows, schema=sch), sys.argv[1])
import collections; print(len(rows["cid"]), collections.Counter(zip(rows["cls"], rows["asset"])).most_common())
print("fee rates", collections.Counter(rows["fee_rate"]))
