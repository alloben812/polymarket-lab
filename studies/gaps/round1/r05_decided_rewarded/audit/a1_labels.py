# Auditor's own label recomputation for RND1-05 (does not import executor code).
import json, re, csv, datetime as dt, glob, sys
from zoneinfo import ZoneInfo
ROOT = "/home/user/polymarket-lab"
c = json.load(open(ROOT + "/data/rewards_yield_map/candidates.json"))
ST = {"New York City": ("LGA", "America/New_York"), "Atlanta": ("ATL", "America/New_York"), "Miami": ("MIA", "America/New_York"),
      "Chicago": ("ORD", "America/Chicago"), "Dallas": ("DAL", "America/Chicago"), "Austin": ("AUS", "America/Chicago"),
      "Houston": ("HOU", "America/Chicago"), "Los Angeles": ("LAX", "America/Los_Angeles"), "San Francisco": ("SFO", "America/Los_Angeles")}
MON = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
UTC = dt.timezone.utc
def load(st):
    rows = {}
    files = [ROOT + f"/data/r05_decided_rewarded/iem/{st}_3.csv"] + glob.glob(ROOT + f"/data/gaps_weather_obs/iem/*{st}*")
    for fn in files:
        for r in csv.DictReader(open(fn)):
            if "metar" not in r: continue
            t = dt.datetime.strptime(r["valid"], "%Y-%m-%d %H:%M").replace(tzinfo=UTC)
            m = r["metar"]
            if " SPECI " in m or m.startswith("SPECI"): continue
            mt = re.search(r" T([01])(\d{3})([01])(\d{3})", m)
            if mt:
                tc = int(mt.group(2)) * (-1 if mt.group(1) == "1" else 1) / 10
            else:
                mb = re.search(r" (M?\d{2})/(M?\d{2})? ", m)
                if not mb: continue
                tc = int(mb.group(1).replace("M", "-"))
            f = round(tc * 9 / 5 + 32 + 1e-9)  # half-up for positives; check later
            import math
            f = math.floor(tc * 9 / 5 + 32 + 0.5 + 1e-9)
            rows[t] = f
    return sorted(rows.items())
cache = {}
out = {}
for cid, v in c.items():
    q = v["question"]
    m = re.match(r"Will the highest temperature in (.+?) be (.+?) on (\w+) (\d+)\?", q)
    if not m or m.group(1) not in ST: continue
    city, b, mon, day = m.groups()
    if "°F" not in b: continue
    mb = re.match(r"between (-?\d+)-(-?\d+)°F", b); lo = hi = None
    if mb: lo, hi = int(mb.group(1)), int(mb.group(2))
    elif b.endswith("or below"): hi = int(re.match(r"(-?\d+)", b).group(1))
    elif b.endswith("or higher"): lo = int(re.match(r"(-?\d+)", b).group(1))
    else: continue
    st, tz = ST[city]
    d = dt.date(2026, MON[mon], int(day))
    if st not in cache: cache[st] = load(st)
    t0 = dt.datetime(d.year, d.month, d.day, tzinfo=ZoneInfo(tz)).astimezone(UTC)
    t1 = t0 + dt.timedelta(days=1)
    rep = [(t, f) for t, f in cache[st] if t0 <= t < t1]
    if not rep: out[cid] = None; continue
    mx = -999; T = None
    for t, f in rep:
        mx = max(mx, f); pub = t + dt.timedelta(seconds=300)
        if hi is not None and mx > hi: T, lab, why = pub, 0, "dead"; break
        if hi is None and mx >= lo: T, lab, why = pub, 1, "certain_high"; break
    if T is None:
        T = max(t1, rep[-1][0] + dt.timedelta(seconds=300))
        lab = int((lo is None or mx >= lo) and (hi is None or mx <= hi)); why = "day_end"
    out[cid] = {"T_ms": int(T.timestamp() * 1000), "label_yes": lab, "reason": why, "n": len(rep)}
ex = json.load(open(ROOT + "/data/r05_decided_rewarded/labels.json"))
print("auditor labelled", sum(1 for x in out.values() if x), "executor", len(ex))
nd = 0
for cid, x in out.items():
    e = ex.get(cid)
    if (x is None) != (e is None) or (x and (x["T_ms"] != e["T_ms"] or x["label_yes"] != e["label_yes"] or x["reason"] != e["reason"])):
        nd += 1; print("DIFF", c[cid]["question"], x, e and {k: e[k] for k in ("T_ms", "label_yes", "reason", "n_reports")})
print("diffs", nd)
g = json.load(open(ROOT + "/data/rewards_yield_map/gamma.json"))
agree = dis = 0
for cid, x in out.items():
    if not x or cid not in g: continue
    gg = g[cid]; op = json.loads(gg["outcomePrices"]) if gg.get("outcomePrices") else None
    if gg.get("closed") and op in (["1", "0"], ["0", "1"]):
        if (op[0] == "1") == bool(x["label_yes"]): agree += 1
        else: dis += 1; print("DISAGREE", gg["question"])
    else: print("unscorable", gg["question"], gg.get("closed"), op)
print("agree", agree, "disagree", dis)
json.dump(out, open(ROOT + "/studies/gaps/round1/r05_decided_rewarded/audit/a1_labels.json", "w"))
