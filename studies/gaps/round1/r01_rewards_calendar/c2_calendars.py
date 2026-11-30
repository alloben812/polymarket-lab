"""Calendar step 2: per universe market, group (T/E/C/S/V), build status (built / U / V) and the event or observation
times. Rules: NOTES_IMPL.md section Calendars. Output data/r01_rewards_calendar/calendar.json and out/calendar_markets.csv."""
import os as _os
LAB = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
HERE = _os.path.dirname(_os.path.abspath(__file__))
import calendar as cal, collections, csv, datetime as dt, json, re, sys, time
from zoneinfo import ZoneInfo
LAB = LAB; D = LAB + "/data/r01_rewards_calendar"; OUT = LAB + "/studies/gaps/round1/r01_rewards_calendar/out"
sys.path.insert(0, LAB + "/studies/gaps/econ_release_lag")
import release_calendar as rc
NY = ZoneInfo("America/New_York")
g = json.load(open(D + "/gamma_extra.json")); gm = json.load(open(LAB + "/data/rewards_yield_map/gamma.json"))
cands = json.load(open(LAB + "/data/rewards_yield_map/candidates.json")); C = sorted(cands)
um = json.load(open(LAB + "/studies/gaps/rewards_yield_map/out/universe_markets.json"))   # ci -> fam, event
rt = json.load(open(LAB + "/data/gaps_weather_rewards/routine_times.json"))
T0 = cal.timegm((2026, 11, 26, 0, 0, 0)); T1 = cal.timegm((2026, 11, 30, 0, 0, 0))   # horizon of the universe days
# routine minutes per station
ROUT = {}
for st, ts in rt.items():
    hours = {t // 3600 for t in ts}
    cnt = collections.Counter((t // 60) % 60 for t in ts)
    ROUT[st] = sorted(m for m, n in cnt.items() if n >= 0.5 * len(hours))
print({k: v for k, v in list(ROUT.items())}, flush=True)
CLK = re.compile(r"(\d{1,2}):(\d\d)\s*([AaPp])\.?[Mm]\.?\s*(?:ET|EST|EDT)")
DAILY = re.compile(r"[Ee]ach date.s price is the price displayed at (\d{1,2}):(\d\d)\s*([AaPp])\.?[Mm]\.?\s*ET on that date")
DEADLINE = {(11, 59, "P"), (12, 1, "A"), (12, 0, "A"), (11, 59, "A")}
def ep(s):
    if not s: return None
    s = s.replace(" ", "T")
    if s.endswith("+00"): s += ":00"
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
def hm24(h, m, ap):
    h = h % 12 + (12 if ap.upper() == "P" else 0); return h, m
cal_out = {}; rows = []
lab_hits = 0
for ci_s, info in um.items():
    ci = int(ci_s); fam = info["fam"]; cid = C[ci]; e = g.get(cid)
    rec = dict(ci=ci, fam=fam, group="V", status="V", why="no calendar group", events=[], obs=[], start=None, station=None)
    if e is None:
        rec["why"] = "market not returned by gamma"
    elif fam == "weather-temperature":
        rec["group"] = "T"
        mm = re.findall(r"ids=([A-Z0-9]{4})", e.get("resolutionSource") or "")
        icao = mm[0] if mm else None
        rec["station"] = icao
        if icao and icao in ROUT and ROUT[icao]:
            rec.update(status="built", why="station routine minutes from lab file", obs=ROUT[icao])
        else:
            rec.update(status="U", why="no station table in lab (%s)" % (icao or "no ICAO in resolutionSource"))
    elif fam in ("economics", "counters"):
        rec["group"] = "E" if fam == "economics" else "C"
        desc = e.get("description") or ""
        slug = gm.get(cid, {}).get("event_slug") or ""
        ev = []
        for r in rc.R:                              # (1) lab release calendar
            if r["pattern"].search(slug) and T0 - 86400 <= r["T"] < T1 + 86400:
                ev.append(r["T"]); lab_hits += 1
        end = ep(e.get("endDate")) or ep(e.get("ev_endDate"))
        clocks = [(int(a), int(b), c.upper()) for a, b, c in CLK.findall(desc)]
        dm = DAILY.search(desc)
        why = "no clock time in rules or lab calendar"
        if dm and re.search(r"for any date|on any date|any day", desc):   # (3) daily, only for 'any date' markets
            h, m = hm24(int(dm.group(1)), int(dm.group(2)), dm.group(3))
            for d in range(26, 30):
                t = dt.datetime(2026, 11, d, h, m, tzinfo=NY).timestamp(); ev.append(t)
            why = "daily %02d:%02d ET in rules" % (h, m)
        if end:                                      # (2) endDate equals a clock time named in the rules
            l = dt.datetime.fromtimestamp(end, NY)
            named = [hm24(a, b, c) for a, b, c in clocks]
            if (l.hour, l.minute) in named and (l.hour, l.minute) not in [(23, 59), (0, 1), (0, 0)]:
                ev.append(end); why = (why + "; " if dm else "") + "endDate = rules clock time"
        ev = sorted(set(ev))
        nondead = [c for c in clocks if (c[0], c[1], c[2]) not in DEADLINE]
        if ev:
            rec.update(status="built", why=why, events=ev)
        elif nondead:
            rec.update(status="U", why="rules name clock time %s not mapped to an event" % (nondead[:2],))
        else:
            rec.update(why=why)
    elif e.get("gameStartTime"):
        rec.update(group="S", start=ep(e["gameStartTime"]), status="built", why="gamma gameStartTime")
    elif fam.startswith(("esports", "tennis", "mma", "nfl", "nba", "cfb", "soccer", "sports")):
        rec["why"] = "sports/esports family, no gameStartTime in gamma"
    cal_out[ci] = rec
    rows.append((ci, fam, rec["group"], rec["status"], rec["station"] or "", len(rec["events"]), rec["why"]))
json.dump({str(k): v for k, v in cal_out.items()}, open(D + "/calendar.json", "w"))
with open(OUT + "/calendar_markets.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["ci", "family", "group", "status", "station", "n_events", "why"]); w.writerows(sorted(rows))
cnt = collections.Counter((r[1] if r[2] != "V" else "V", r[3]) for r in rows)
print("lab calendar hits", lab_hits); print(sorted(cnt.items(), key=lambda x: str(x)))
print(collections.Counter(r[2:4] for r in rows))
