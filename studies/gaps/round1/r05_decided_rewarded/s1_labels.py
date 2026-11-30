"""RND1-05 step 1: decided-time labels (family i, US daily highest temperature) and the rewarded market-day table.
usage: python3 -I s1_labels.py
Reads data/rewards_yield_map/{candidates,gamma,params}.json, out/map_market.csv, Iowa Mesonet raw METAR text
(data/r05_decided_rewarded/iem for 26-30 Nov, data/gaps_weather_obs/iem for 28 Oct-12 Nov). No settlement is read here.
Writes data/r05_decided_rewarded/labels.json, mdays.csv ; out/labels_summary.csv
"""
import csv, datetime as dt, json, re, sys, collections
from zoneinfo import ZoneInfo

ROOT = "/home/user/polymarket-lab"
RYM = ROOT + "/data/rewards_yield_map"
DAT = ROOT + "/data/r05_decided_rewarded"
HERE = ROOT + "/studies/gaps/round1/r05_decided_rewarded"
UTC = dt.timezone.utc
CITY = {"nyc": ("KLGA", "America/New_York"), "atlanta": ("KATL", "America/New_York"), "miami": ("KMIA", "America/New_York"),
        "chicago": ("KORD", "America/Chicago"), "dallas": ("KDAL", "America/Chicago"), "austin": ("KAUS", "America/Chicago"),
        "houston": ("KHOU", "America/Chicago"), "denver": ("KDEN", "America/Denver"),
        "los-angeles": ("KLAX", "America/Los_Angeles"), "san-francisco": ("KSFO", "America/Los_Angeles"),
        "seattle": ("KSEA", "America/Los_Angeles")}
MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
TG = re.compile(r"\sT([01])(\d{3})([01])(\d{3})(?=\s|$)")
BODY = re.compile(r"\s(M?\d{2})/(M?\d{2})?\s")
PUBLIC_LAG = 300
SLUG = re.compile(r"^(?:polyv2-)?highest-temperature-(?:atomic-)?in-(.+?)-on-([a-z]+)-(\d{1,2})-(\d{4})(?:-(.*))?$")


def c10_to_f(t10):
    return (18 * t10 + 3250) // 100


def parse_value(raw):
    s = " " + raw.strip() + " "
    m = TG.search(s)
    if m:
        return (-1 if m.group(1) == "1" else 1) * int(m.group(2))
    b = BODY.search(s.split(" RMK")[0] + " ")
    if b:
        return int(b.group(1).replace("M", "-")) * 10
    return None


def load_obs(icao, files):
    rows = {}
    for path in files:
        try:
            f = open(path)
        except FileNotFoundError:
            continue
        with f:
            rd = csv.reader(f)
            next(rd)
            for p in rd:
                if len(p) < 3:
                    continue
                try:
                    ts = int(dt.datetime.strptime(p[1], "%Y-%m-%d %H:%M").replace(tzinfo=UTC).timestamp())
                except ValueError:
                    continue
                c10 = parse_value(",".join(p[2:]))
                rows[ts] = (ts, c10, None if c10 is None else c10_to_f(c10))   # later file / later row wins
    return [rows[k] for k in sorted(rows)]


def parse_bucket(q):
    q = q.replace("°F", "").replace("°F", "")
    m = re.search(r"be (-?\d+) or below on", q)
    if m:
        return None, int(m.group(1))
    m = re.search(r"be (-?\d+) or higher on", q)
    if m:
        return int(m.group(1)), None
    m = re.search(r"between (-?\d+)-(-?\d+) on", q)
    if m:
        return int(m.group(1)), int(m.group(2))
    return "unparsed"


def day_bounds(tzname, d):
    tz = ZoneInfo(tzname)
    a = dt.datetime(d.year, d.month, d.day, tzinfo=tz)
    n = d + dt.timedelta(days=1)
    b = dt.datetime(n.year, n.month, n.day, tzinfo=tz)
    return int(a.timestamp()), int(b.timestamp())


def main():
    cands = json.load(open(RYM + "/candidates.json"))
    gamma = json.load(open(RYM + "/gamma.json"))
    params = json.load(open(RYM + "/params.json"))
    CIDS = sorted(cands)
    fam = {}
    with open(ROOT + "/studies/gaps/rewards_yield_map/out/map_market.csv") as f:
        for r in csv.DictReader(f):
            fam[r["cid"]] = r["fam"]
    obs_cache = {}

    def obs(icao):
        if icao not in obs_cache:
            a = icao[1:]
            obs_cache[icao] = load_obs(icao, [f"{ROOT}/data/gaps_weather_obs/iem/{a}_3.csv", f"{DAT}/iem/{a}_3.csv"])
        return obs_cache[icao]

    labels, unl = {}, {}
    for ci, cid in enumerate(CIDS):
        g = gamma.get(cid)
        slug = (g or {}).get("slug") or cands[cid]["slug"]
        q = (g or {}).get("question") or cands[cid]["question"]
        f_ = fam.get(cid, "outside-universe")
        m = SLUG.match(slug)
        if not m or "emperature" not in slug:
            unl[cid] = (f_, "family not labelled")
            continue
        city, mon, day, yr, tail = m.group(1), m.group(2), int(m.group(3)), int(m.group(4)), m.group(5)
        if slug.startswith("lowest") or "lowest-temperature" in slug:
            unl[cid] = (f_, "lowest-temperature market")
            continue
        if city not in CITY:
            unl[cid] = (f_, "non-US station (series not used by the lab)")
            continue
        if tail and "unavailable" in tail:
            unl[cid] = (f_, "bucket 'unavailable'")
            continue
        b = parse_bucket(q)
        if b == "unparsed":
            unl[cid] = (f_, "bucket text unparsed")
            continue
        icao, tzn = CITY[city]
        d = dt.date(yr, MONTHS[mon], day)
        t0, t1 = day_bounds(tzn, d)
        rep = [(t, f) for (t, c10, f) in obs(icao) if f is not None and t0 <= t < t1]
        if not rep:
            unl[cid] = (f_, "no routine report on the local day")
            continue
        lo, hi = b
        runmax = None
        T = None; reason = None; yes = None
        for t, f in rep:                           # reports in time order, public at t + 300 s
            runmax = f if runmax is None else max(runmax, f)
            pub = t + PUBLIC_LAG
            if hi is not None and runmax > hi:
                T, reason, yes = pub, "dead", 0
                break
            if hi is None and lo is not None and runmax >= lo:
                T, reason, yes = pub, "certain_high", 1
                break
        if T is None:                               # day end
            T = max(t1, rep[-1][0] + PUBLIC_LAG)
            mx = max(f for _, f in rep)
            inside = (lo is None or mx >= lo) and (hi is None or mx <= hi)
            reason, yes = "day_end", int(inside)
        labels[cid] = {"ci": ci, "family": "weather-us-highest", "city": city, "icao": icao, "obs_date": str(d), "lo": lo, "hi": hi,
                       "T_ms": T * 1000, "T": dt.datetime.fromtimestamp(T, UTC).strftime("%Y-%m-%d %H:%M:%S"), "reason": reason,
                       "label_yes": yes, "event_id": cands[cid]["event_id"], "slug": slug, "question": q,
                       "n_reports": len(rep)}
    json.dump(labels, open(DAT + "/labels.json", "w"), indent=0)
    # market-day table (all params market-days)
    rows = []
    for ci, cid in enumerate(CIDS):
        g = gamma.get(cid) or {}
        ct = g.get("closedTime")
        close_date = ct[:10] if ct else None
        for D, p in sorted(params.get(cid, {}).items()):
            open_ = (close_date is None) or (D <= close_date)
            lab = labels.get(cid)
            Dstart = int(dt.datetime.strptime(D, "%Y-%m-%d").replace(tzinfo=UTC).timestamp() * 1000)
            Dend = Dstart + 86400000
            post = bool(lab and lab["T_ms"] < Dend)
            rows.append({"ci": ci, "cid": cid, "date": D, "family": (labels[cid]["family"] if lab else unl[cid][0]),
                         "unl_reason": "" if lab else unl[cid][1], "labelled": int(lab is not None), "open_on_day": int(open_),
                         "rate": p["rate"], "msz": p["msz"], "v": p["v"], "post_decision_in_day": int(post),
                         "T_ms": lab["T_ms"] if lab else "", "event_id": cands[cid]["event_id"],
                         "closed_time": ct or ""})
    with open(DAT + "/mdays.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    c = collections.Counter(r["unl_reason"] or "labelled (family i, US highest temperature)" for r in rows if r["open_on_day"])
    print("market-days open on day:", sum(c.values()))
    for k, v in c.most_common():
        print(v, k)
    print("labelled markets", len(labels), collections.Counter(l["reason"] for l in labels.values()))
    print("post-decision md:", sum(r["post_decision_in_day"] for r in rows if r["open_on_day"]))


main()
