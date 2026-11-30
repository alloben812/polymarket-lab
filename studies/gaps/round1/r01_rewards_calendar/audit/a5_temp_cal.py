# Auditor's own code: temperature calendars. ICAO from gamma resolutionSource, routine minutes of the hour from the lab file
# (a minute is routine when it appears in >= 50% of the file's hours: the executor's stated rule, re-implemented here),
# fraction of the hour gated with (-5,+10). Sample: the D3-carrying markets plus 6 markets fixed by sha256(cid) order.
import json, re, hashlib, collections, pandas as pd
LAB = "/home/user/polymarket-lab"; O = LAB + "/studies/gaps/rewards_yield_map/out/"
mm = pd.read_csv(O + "map_market.csv", usecols=["ci", "cid", "question", "fam"])
gx = json.load(open(LAB + "/data/r01_rewards_calendar/gamma_extra.json"))
rt = json.load(open(LAB + "/data/gaps_weather_rewards/routine_times.json"))
cal = pd.read_csv(LAB + "/studies/gaps/round1/r01_rewards_calendar/out/calendar_markets.csv")
def routine(st):
    ts = rt[st]; hours = {t // 3600 for t in ts}; c = collections.Counter((t // 60) % 60 for t in ts)
    return sorted(k for k, v in c.items() if v >= 0.5 * len(hours))
tm = mm[mm.fam == "weather-temperature"].copy()
tm["h"] = tm.cid.map(lambda c: hashlib.sha256(c.encode()).hexdigest())
sample = sorted(set(tm.sort_values("h").ci.head(6)) | {32, 267, 423, 687, 1140, 1300})
for ci in sample:
    r = mm[mm.ci == ci].iloc[0]; g = gx.get(r.cid, {})
    src = g.get("resolutionSource") or ""; mt = re.search(r"ids=([A-Z0-9]{4})", src)
    st = mt.group(1) if mt else None
    rm = routine(st) if st in rt else None
    gated = len({(k + d) % 60 for k in rm for d in range(-5, 10)}) if rm else None
    e = cal[cal.ci == ci].iloc[0]
    print(ci, r.question[:60], "| my station", st, "routine", rm, "gated/60", gated, "| executor", e.status, e.station)
