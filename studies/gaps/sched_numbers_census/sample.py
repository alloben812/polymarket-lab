"""Census counts (metadata) and the frozen tape sample (protocol: Data 3, Anchor). No outcome statistic here.
Output: out/census_counts.json, data/gaps_sched_census/sample.json"""
import gzip, json, random, re, sys, calendar, collections
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/sched_numbers_census")
from classify import classify
from pmlab.gamma import jfield

D = "/home/user/polymarket-lab/data/gaps_sched_census"
OUT = "/home/user/polymarket-lab/studies/gaps/sched_numbers_census/out"
ET = ZoneInfo("America/New_York")
SPLIT = calendar.timegm((2026, 10, 15, 0, 0, 0))
LO, HI = calendar.timegm((2026, 8, 1, 0, 0, 0)), calendar.timegm((2026, 11, 29, 23, 59, 59))
EXACT_FAMS = {"netflix_top10", "eggs_cpi_avg_price", "eia_crude", "mortgage_pmms"}
MONTHS = "january february march april may june july august september october november december".split()


def ts(s):
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()) if s else None


TIME_RX = re.compile(r"(Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday),\s+([A-Z][a-z]+)\s+(\d{1,2}),\s+(\d{4}),?\s+(\d{1,2}):(\d{2})\s*(AM|PM)\s*ET")


def rules_time(desc):
    """explicit publication time '<weekday>, <Month> <d>, <yyyy>, <h>:<mm> AM/PM ET' near update/publish/release words"""
    for m in TIME_RX.finditer(desc or ""):
        ctx = desc[max(0, m.start() - 120):m.start()].lower()
        if not re.search(r"update|publish|release|announce", ctx):
            continue
        mon = MONTHS.index(m.group(2).lower()) + 1
        h = int(m.group(5)) % 12 + (12 if m.group(7) == "PM" else 0)
        return int(datetime(int(m.group(4)), mon, int(m.group(3)), h, int(m.group(6)), tzinfo=ET).timestamp())
    return None


# CPI release seconds from the econ study's calendar (for the eggs family)
econ = json.load(open("/home/user/polymarket-lab/data/gaps_econ/markets.json"))["markets"]
CPI_T = {r.split("-")[2]: T for r, T in {(m["release"], m["T"]) for m in econ if m["release"].startswith("US-CPI-")}}

ev_closed = json.load(gzip.open(f"{D}/events_closed.json.gz"))
ev_open = json.load(gzip.open(f"{D}/events_open.json.gz"))

# ---------- census counts (metadata only)
cen = collections.defaultdict(lambda: {"group": None, "events": 0, "events_ge1k": 0, "markets": 0, "volume": 0.0,
                                       "by_month": collections.Counter(), "vol_by_month": collections.Counter(),
                                       "fee_types": collections.Counter(), "fee_rates": collections.Counter(),
                                       "open_events": 0, "open_volume": 0.0, "example": None})
for e in ev_closed:
    f, g = classify(e["title"])
    if not f:
        continue
    end = ts(e["endDate"])
    if end is None or not (LO <= end <= HI):
        continue
    c = cen[f]; c["group"] = g
    v = float(e.get("volume") or 0)
    c["events"] += 1; c["events_ge1k"] += v >= 1000; c["markets"] += len(e["markets"]); c["volume"] += v
    mon = datetime.utcfromtimestamp(end).strftime("%Y-%m")
    c["by_month"][mon] += 1; c["vol_by_month"][mon] += v
    for m in e["markets"]:
        c["fee_types"][str(m.get("feeType"))] += 1
        c["fee_rates"][str((m.get("feeSchedule") or {}).get("rate"))] += 1
    c["example"] = c["example"] or e["slug"]
for e in ev_open:
    f, g = classify(e["title"])
    if f:
        cen[f]["group"] = g; cen[f]["open_events"] += 1; cen[f]["open_volume"] += float(e.get("volume") or 0)
json.dump(cen, open(f"{OUT}/census_counts.json", "w"), indent=1, default=dict)

# ---------- eligibility and draw
elig = [f for f, c in cen.items() if c["group"] == "NEW" and c["events"] >= 4 and c["volume"] >= 100_000]
elig.sort(key=lambda f: -cen[f]["volume"])
print("eligible:", [(f, cen[f]["events"], round(cen[f]["volume"])) for f in elig])
rng = random.Random(20261130)
sample = []
for f in elig:
    evs = sorted([e for e in ev_closed if classify(e["title"])[0] == f and float(e.get("volume") or 0) >= 1000
                  and ts(e["endDate"]) and LO <= ts(e["endDate"]) <= HI], key=lambda e: e["slug"])
    k = 12 if f == "earnings_beat" else 6
    early = [e for e in evs if ts(e["endDate"]) < SPLIT]
    late = [e for e in evs if ts(e["endDate"]) >= SPLIT]
    pick = rng.sample(early, min(k, len(early))) + rng.sample(late, min(k, len(late)))
    for e in pick:
        T, ttype = None, "D"
        rt = rules_time(e["description"])
        if f == "eggs_cpi_avg_price":
            m = re.search(r"eggs in (\w+)", e["title"].lower())
            # the CPI of month M is released in month M+1; the econ calendar is keyed by the reference month
            T = CPI_T.get(m.group(1)) if m else None
            ttype = "exact:econ_cpi_calendar" if T else "D (CPI month not in econ calendar)"
        elif rt:
            T, ttype = rt, "exact:rules_text"
        elif f in EXACT_FAMS:
            ttype = "D (exact family but no time parsed)"
        mk = []
        for m in e["markets"]:
            vol = float(m.get("volumeNum") or 0)
            pr = jfield(m.get("outcomePrices")) or []
            outs = jfield(m.get("outcomes")) or []
            try:
                prf = [float(x) for x in pr]
            except (TypeError, ValueError):
                prf = []
            winner = outs[prf.index(1.0)] if (1.0 in prf and len(outs) == len(prf)) else None
            mk.append({"cond": m["conditionId"], "slug": m["slug"], "q": m.get("question"), "vol": vol, "outcomes": outs,
                       "winner": winner, "rate": (m.get("feeSchedule") or {}).get("rate"), "feeType": m.get("feeType")})
        mk = sorted([m for m in mk if m["vol"] >= 100], key=lambda m: -m["vol"])[:8]
        sample.append({"family": f, "slug": e["slug"], "title": e["title"], "end": ts(e["endDate"]),
                       "part": "early" if ts(e["endDate"]) < SPLIT else "late", "T": T, "anchor": ttype,
                       "event_volume": float(e.get("volume") or 0), "markets": mk})
json.dump({"eligible": elig, "events": sample}, open(f"{D}/sample.json", "w"), indent=1)
print("events", len(sample), "markets", sum(len(s["markets"]) for s in sample))
for f in elig:
    ss = [s for s in sample if s["family"] == f]
    print(f, len(ss), sum(len(s["markets"]) for s in ss), collections.Counter(s["anchor"] for s in ss))
