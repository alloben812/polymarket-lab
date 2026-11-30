"""Market list of lead 3 from the gamma listing (gamma_list.py). No outcome is used for selection.

usage: python3 -I build_markets.py <events.jsonl.gz> <out_dir_data> <out_dir_small>
Classes: pilot/exp_fav.py classify() (exp_fav 1.2.1), i.e. above-on-<date> (no hour suffix), <asset>-price-on-<date>
between and its two tails, what-price-will-<asset>-hit-on-<date> reach / dip, daily Up or Down
(<asset>-up-or-down-on-<date> with tag crypto-prices, or <asset>-updown-1d-<ts>) with a 24 h window
(eventStartTime -> endDate = 86400 s +- 60 s). Fee rate 0.01 is taken as true for all (protocol mapping 5); the gamma
rate is stored for information.
Writes markets.parquet (explicit schema) and hours.txt (planned hours), small copies to out/.
"""
import sys, os, re, json, gzip, datetime as dt, zlib
from zoneinfo import ZoneInfo
import pyarrow as pa, pyarrow.parquet as pq

EV, OUTD, OUTS = sys.argv[1:4]
ET = ZoneInfo("America/New_York")
MON = "(january|february|march|april|may|june|july|august|september|october|november|december)"
DATE_RE = rf"(?:{MON})-\d{{1,2}}-\d{{4}}"   # exp_fav.py line 135
A0 = dt.datetime(2026, 8, 18, tzinfo=dt.timezone.utc)
A1 = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)


def classify(es, ms, tags):
    """copy of pilot/exp_fav.py classify() (lines 278-305), same regexes"""
    m = re.fullmatch(rf"([a-z0-9]+)-above-on-{DATE_RE}", es)
    if m and re.fullmatch(rf"[a-z0-9]+-above-[a-z0-9]+-on-{DATE_RE}", ms):
        return "above", m.group(1)
    m = re.fullmatch(rf"([a-z0-9]+)-price-on-{DATE_RE}", es)
    if m and ("crypto" in tags or "crypto-prices" in tags):
        if "-between-" in ms:
            return "between", m.group(1)
        if "-less-than-" in ms or "-greater-than-" in ms:
            return "between-tail", m.group(1)
        return None
    m = re.fullmatch(rf"what-price-will-([a-z0-9]+)-hit-on-{DATE_RE}", es)
    if m and ("crypto" in tags or "crypto-prices" in tags):
        if re.fullmatch(rf"will-[a-z0-9]+-reach-[a-z0-9]+-on-{DATE_RE}", ms):
            return "reach", m.group(1)
        if re.fullmatch(rf"will-[a-z0-9]+-dip-to-[a-z0-9]+-on-{DATE_RE}", ms):
            return "dip", m.group(1)
        return None
    m = re.fullmatch(r"([a-z0-9]+)-updown-1d-(\d+)", es)
    if m:
        return "updown-daily", m.group(1)
    m = re.fullmatch(rf"([a-z0-9]+)-up-or-down-on-{DATE_RE}", es)
    if m and "crypto-prices" in tags:
        return "updown-daily", m.group(1)
    return None


def ptime(s):
    if not s:
        return None
    s = s.replace(" ", "T").replace("+00:00:00", "+00:00")
    if s.endswith("+00"):
        s = s + ":00"
    s = s.replace("Z", "+00:00")
    try:
        return dt.datetime.fromisoformat(s)
    except ValueError:
        return None


ASSET = {"bitcoin": "BTC", "btc": "BTC", "ethereum": "ETH", "eth": "ETH", "solana": "SOL", "sol": "SOL", "xrp": "XRP",
         "dogecoin": "DOGE", "doge": "DOGE", "hype": "HYPE", "bnb": "BNB"}
rows, rej = [], {}
seen = set()
def lines(p):
    try:
        with gzip.open(p, "rt") as fh:
            for line in fh:
                yield line
    except EOFError:
        return


if True:
    for line in lines(EV):
        try:
            e = json.loads(line)
        except Exception:
            break
        tags = {t.get("slug") for t in (e.get("tags") or [])}
        es = e.get("slug") or ""
        if re.search(r"-updown-(5m|15m|1h|4h)-", es):
            continue
        for m in e.get("markets") or []:
            c = classify(es, m.get("slug") or "", tags)
            if c is None:
                continue
            if not ({"crypto", "crypto-prices"} & tags):      # the rule names crypto markets only (stock "above" out)
                rej["not crypto"] = rej.get("not crypto", 0) + 1
                continue
            typ, asset = c
            cid = m.get("conditionId")
            if not cid or cid in seen:
                continue
            end = ptime(m.get("endDate"))
            if end is None:
                rej["no endDate"] = rej.get("no endDate", 0) + 1
                continue
            if typ == "updown-daily":
                mm = re.fullmatch(r"[a-z0-9]+-updown-1d-(\d+)", es)
                st = int(mm.group(1)) if mm else (ptime(m.get("eventStartTime") or e.get("startTime")).timestamp()
                                                   if (m.get("eventStartTime") or e.get("startTime")) else None)
                if st is not None and abs(end.timestamp() - st - 86400) > 60:
                    rej["updown window not 24 h"] = rej.get("updown window not 24 h", 0) + 1
                    continue
            seen.add(cid)
            try:
                toks = json.loads(m.get("clobTokenIds") or "[]")
                outs = json.loads(m.get("outcomes") or "[]")
                op = json.loads(m.get("outcomePrices") or "[]")
            except Exception:
                toks, outs, op = [], [], []
            ct = ptime(m.get("closedTime"))
            fs = m.get("feeSchedule") or {}
            r0 = r1 = None
            if len(op) == 2:
                try:
                    a, b = float(op[0]), float(op[1])
                    if {a, b} == {0.0, 1.0}:
                        r0, r1 = a, b
                except Exception:
                    pass
            rows.append(dict(cid=cid, slug=m.get("slug"), event_slug=es, type=typ, asset=ASSET.get(asset, asset.upper()),
                             end_ms=int(end.timestamp() * 1000), close_ms=int(ct.timestamp() * 1000) if ct else None,
                             token0=str(toks[0]) if len(toks) == 2 else None, token1=str(toks[1]) if len(toks) == 2 else None,
                             out0=outs[0] if len(outs) == 2 else None, out1=outs[1] if len(outs) == 2 else None,
                             result0=r0, result1=r1, outcome_prices=m.get("outcomePrices"),
                             min_size=float(m.get("orderMinSize") or 5), gamma_fee_rate=fs.get("rate"),
                             fees_enabled=m.get("feesEnabled"), closed=bool(m.get("closed")),
                             asset_day=end.astimezone(ET).date().isoformat(), series=",".join(
                                 s.get("slug") or "" for s in (e.get("series") or [])),
                             resolution_source=m.get("resolutionSource") or e.get("resolutionSource")))

SCHEMA = pa.schema([("cid", pa.string()), ("slug", pa.string()), ("event_slug", pa.string()), ("type", pa.string()),
                    ("asset", pa.string()), ("end_ms", pa.int64()), ("close_ms", pa.int64()), ("token0", pa.string()),
                    ("token1", pa.string()), ("out0", pa.string()), ("out1", pa.string()), ("result0", pa.float64()),
                    ("result1", pa.float64()), ("outcome_prices", pa.string()), ("min_size", pa.float64()),
                    ("gamma_fee_rate", pa.float64()), ("fees_enabled", pa.bool_()), ("closed", pa.bool_()),
                    ("asset_day", pa.string()), ("series", pa.string()), ("resolution_source", pa.string()),
                    ("in_archive", pa.bool_()), ("w_start_ms", pa.int64()), ("w_end_ms", pa.int64())])
hours = set()
for r in rows:
    ws = r["end_ms"] - 3600000
    we = r["close_ms"] if r["close_ms"] is not None else r["end_ms"]   # window [endDate - 3600 s, close)
    r["w_start_ms"], r["w_end_ms"] = ws, we
    r["in_archive"] = ws >= A0.timestamp() * 1000 and max(we, ws) <= A1.timestamp() * 1000
    if r["in_archive"]:
        h = ws // 3600000 * 3600000
        while h < we:
            hours.add(dt.datetime.fromtimestamp(h / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H"))
            h += 3600000
T = pa.table({f.name: pa.array([r.get(f.name) for r in rows], type=f.type) for f in SCHEMA}, schema=SCHEMA)
pq.write_table(T, os.path.join(OUTD, "markets.parquet"))
with open(os.path.join(OUTD, "hours.txt"), "w") as fo:
    fo.write("\n".join(sorted(hours)) + "\n")
small = T.select(["cid", "slug", "type", "asset", "end_ms", "close_ms", "result0", "asset_day", "in_archive"])
pq.write_table(small, os.path.join(OUTS, "markets_small.parquet"))
import collections
print("markets", len(rows), "in archive", sum(r["in_archive"] for r in rows), "hours", len(hours), "rejected", rej)
print(collections.Counter((r["type"], r["asset"]) for r in rows if r["in_archive"]))
print("no 0/1 result (in archive):", sum(1 for r in rows if r["in_archive"] and r["result0"] is None))
