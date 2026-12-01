"""Step 1 (no price, no outcome is read): candidate ladder events, family, publication time P, period, weather sample.
Reads the closed-market listings (calibration_map listing for endDate 08-25..12-03, own listing for 08-01..08-24),
classify() of calibration_map/common.py (first match wins), econ_release_lag/release_calendar.py, city_tz.csv.
Writes candidates.csv (all candidate events) -- the ladder list proper (after the whole-event fetch) is built in s3."""
import csv, glob, hashlib, re, sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "studies/gaps/calibration_map"))
sys.path.insert(0, str(ROOT / "studies/gaps/econ_release_lag"))
import common  # noqa: E402
import release_calendar as rc  # noqa: E402

DATA = ROOT / "data" / "r03_modal_bucket"
TUNE = (datetime(2026, 8, 1, tzinfo=timezone.utc).timestamp(), datetime(2026, 10, 1, tzinfo=timezone.utc).timestamp())
REPORT = (TUNE[1], datetime(2026, 12, 1, tzinfo=timezone.utc).timestamp())
MON = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
PAT = re.compile(r"^(highest|lowest)-temperature-in-(.+)-on-([a-z]+)-(\d+)-(\d{4})$")


def period(P):
    if TUNE[0] <= P < TUNE[1]:
        return "tune"
    if REPORT[0] <= P < REPORT[1]:
        return "report"
    return "outside"


def main():
    tz = {r["city_slug"]: r["iana_tz"] for r in csv.DictReader(open(HERE / "city_tz.csv"))}
    files = sorted(glob.glob(str(ROOT / "data/gaps_calibration_map/listing/*.jsonl.gz")) + glob.glob(str(DATA / "listing/*.jsonl.gz")))
    ev = {}
    for f in files:
        for m in common.read_jsonl(f):
            fam, _, _ = common.classify(m)
            if fam not in ("economics", "counters", "weather-temp"):
                continue
            e = ev.setdefault(m["event"], {"fam": {}, "n": 0, "neg": False, "end": set(), "ests": []})
            e["fam"][fam] = e["fam"].get(fam, 0) + 1
            e["n"] += 1
            e["neg"] = e["neg"] or bool(m.get("negRisk"))
            e["end"].add(m.get("endDate"))
            e["ests"].append(m.get("eventStartTime"))
    rows = []
    for slug, e in ev.items():
        fam = max(e["fam"], key=e["fam"].get)
        mixed = len(e["fam"]) > 1
        end = max(common.ts(x) for x in e["end"] if x)
        r = {"family": fam, "event": slug, "n_listed": e["n"], "negRisk": int(e["neg"]), "mixed_family": int(mixed), "endDate_max": datetime.fromtimestamp(end, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "P": "", "P_src": "", "calendar_id": "", "tier": "", "status": "", "sample": 0, "sha1": hashlib.sha1(slug.encode()).hexdigest()}
        if not e["neg"]:
            r["status"] = "not_negrisk"
        elif fam == "economics":
            row = rc.match(slug)
            if row:
                r.update(P=row["T"], P_src="calendar", calendar_id=row["id"], tier=row["tier"])
            else:
                r["status"] = "economics_not_in_calendar:" + (rc.excluded_reason(slug) or "no row")
        elif fam == "counters":
            r.update(P=int(end), P_src="gamma endDate")
        else:
            m = PAT.match(slug)
            if not m or m.group(2) not in tz or m.group(3) not in MON:
                r["status"] = "weather_slug_unparsed"
            else:
                d = datetime(int(m.group(5)), MON[m.group(3)], int(m.group(4)))
                nxt = (d + timedelta(days=1)).replace(tzinfo=ZoneInfo(tz[m.group(2)]))
                r.update(P=int(nxt.timestamp()), P_src="slug+tz:" + m.group(2))
        if r["P"] != "":
            r["period"] = period(r["P"])
            if r["period"] == "outside":
                r["status"] = "P_outside_periods"
        else:
            r["period"] = ""
        rows.append(r)
    # weather control sample: sorted by sha1(slug), first 300 of each period among eligible candidates
    for per in ("tune", "report"):
        w = sorted([r for r in rows if r["family"] == "weather-temp" and r["period"] == per and not r["status"]], key=lambda r: r["sha1"])
        for i, r in enumerate(w):
            r["sample"] = 1 if i < 300 else 0
            if i >= 300:
                r["status"] = "weather_beyond_first_300"
    for r in rows:
        if r["family"] != "weather-temp" and not r["status"]:
            r["sample"] = 1
    rows.sort(key=lambda r: (r["family"], r["P"] if r["P"] != "" else 0, r["event"]))
    cols = ["family", "event", "period", "P", "P_src", "calendar_id", "tier", "n_listed", "negRisk", "mixed_family", "endDate_max", "sha1", "sample", "status"]
    with open(HERE / "candidates.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in cols})
    import collections
    c = collections.Counter((r["family"], r["period"], r["sample"], r["status"]) for r in rows)
    for k, v in sorted(c.items()):
        print(k, v)


if __name__ == "__main__":
    main()
