"""Calendar step 1: extra gamma fields (gameStartTime, event start/end/eventDate, description, resolutionSource) for the
universe markets. UA research-probe/1.0, 0.6 s between requests, 429 -> 90 s pause, 403 final. Output
data/r01_rewards_calendar/gamma_extra.json. Only gamma fields of markets already in the universe."""
import os as _os
LAB = _os.path.abspath(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../../.."))
HERE = _os.path.dirname(_os.path.abspath(__file__))
import json, time, urllib.request, urllib.parse, sys
D = LAB + "/data/r01_rewards_calendar"
cands = json.load(open(LAB + "/data/rewards_yield_map/candidates.json"))
ids = sorted(cands)
out = {}
try:
    out = json.load(open(D + "/gamma_extra.json"))
except Exception:
    pass


def get(params):
    url = "https://gamma-api.polymarket.com/markets?" + urllib.parse.urlencode(params)
    for a in range(5):
        req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                ra = int(e.headers.get("Retry-After") or 0); print("429, pause", max(90, ra), file=sys.stderr); time.sleep(max(90, ra)); continue
            if e.code == 403:
                print("403 final", file=sys.stderr); sys.exit(2)
            print("HTTP", e.code, file=sys.stderr); time.sleep(5)
        except Exception as e:
            print("err", e, file=sys.stderr); time.sleep(5)
    return None


KEEP = ["conditionId", "gameStartTime", "eventStartTime", "startDate", "endDate", "endDateIso", "umaEndDate", "description",
        "resolutionSource", "sportsMarketType", "gameId", "line"]
B = 20
for i in range(0, len(ids), B):
    chunk = [c for c in ids[i:i + B] if c not in out]
    for closed in ("false", "true"):
        want = [c for c in chunk if c not in out]
        if not want:
            break
        rows = get([("condition_ids", c) for c in want] + [("closed", closed), ("limit", str(len(want)))])
        time.sleep(0.6)
        for m in rows or []:
            r = {k: m.get(k) for k in KEEP}
            ev = (m.get("events") or [{}])[0]
            r["ev_startTime"] = ev.get("startTime"); r["ev_endDate"] = ev.get("endDate"); r["ev_startDate"] = ev.get("startDate")
            r["ev_eventDate"] = ev.get("eventDate"); r["ev_description"] = (ev.get("description") or "")[:1500]
            r["ev_title"] = ev.get("title"); r["ev_series"] = ev.get("seriesSlug")
            r["description"] = (r["description"] or "")[:1500]
            out[m["conditionId"]] = r
    if (i // B) % 10 == 0:
        json.dump(out, open(D + "/gamma_extra.json", "w")); print(i, len(out), flush=True)
json.dump(out, open(D + "/gamma_extra.json", "w"))
print("done", len(out), "of", len(ids))
