"""ESPN goal times for up to 40 matches of the RND1-04 sample (protocol: public ESPN endpoints and limits of studies/gaps/sports_score_lag/).
usage: python3 -I espn_fetch.py <data_dir> <repo_root> <out_json>
Matches: events with a guard-passing RND1-04 event whose slug prefix is a league ESPN endpoint of sports_score_lag (epl, lal, bun, sea, fl1, ucl, uel), ordered by sha1 of
the event slug, first 40. One request per 2.1 s, UA research-probe/1.0, 429 -> 90 s pause, 403 -> stop (final). Team names from the lab listing (spread rows of the event)."""
import sys, os, json, gzip, glob, time, hashlib, re, difflib, unicodedata, urllib.request, urllib.error
import pandas as pd
D, root, outp = sys.argv[1:4]
LEAGUE = {"epl": "eng.1", "lal": "esp.1", "bun": "ger.1", "sea": "ita.1", "fl1": "fra.1", "ucl": "uefa.champions", "uel": "uefa.europa"}
ESPN = "https://site.api.espn.com/apis/site/v2/sports/soccer"
ev = pd.read_parquet(f"{D}/events_work/events.parquet")
G = ev[ev.guard]
evs = sorted(set(G.event), key=lambda s: hashlib.sha1(s.encode()).hexdigest())
evs = [e for e in evs if e.split("-")[0] in LEAGUE][:40]
print("matches chosen", len(evs), flush=True)
names = {}
for p in sorted(glob.glob(f"{root}/data/gaps_calibration_map/listing/*.jsonl.gz")):
    for l in gzip.open(p, "rt"):
        if '"spreads"' not in l: continue
        r = json.loads(l)
        if r.get("event") in evs and r.get("sportsMarketType") == "spreads" and "spread-home" in r["slug"] and r["event"] not in names:
            names[r["event"]] = r["outcomes"][:2]
print("team names found for", len(names), flush=True)
last = [0.0]; stop = [False]
def get(url):
    for att in range(5):
        w = last[0] + 2.1 - time.time()
        if w > 0: time.sleep(w)
        last[0] = time.time()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 403:
                print("403 final", url, flush=True); stop[0] = True; return None
            if e.code == 429:
                print("429 pause 90 s", flush=True); time.sleep(90); continue
            print("http", e.code, url, flush=True); return None
        except Exception as e:
            print("err", e, flush=True); time.sleep(5)
    return None
def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(fc|cf|afc|sc|ac|ssc|as|ss|sk|fk|rc|rcd|ud|cd|sv|vfb|vfl|tsg|bv|club|de|of|the|1|ca|us|sd|cd|ud)\b", " ", s)
    return re.sub(r"[^a-z0-9 ]", " ", s).strip()
def sim(a, b):
    a, b = norm(a), norm(b)
    r = difflib.SequenceMatcher(None, a, b).ratio()
    if a and b and (a in b or b in a): r = max(r, 0.9)
    if set(a.split()) & set(b.split()): r = max(r, 0.75)
    return r
sc_cache = {}
out = {}
starts = ev.groupby("event").start_ms.first()
for e in evs:
    if stop[0]: break
    lg = LEAGUE[e.split("-")[0]]
    rec = {"league": lg, "teams": names.get(e)}
    st = pd.to_datetime(int(starts[e]), unit="ms", utc=True)
    found = None
    if e in names:
        for dd in (st, st - pd.Timedelta(days=1)):
            key = (lg, dd.strftime("%Y%m%d"))
            if key not in sc_cache:
                sc_cache[key] = get(f"{ESPN}/{lg}/scoreboard?dates={key[1]}")
            sb = sc_cache[key]
            if not sb: continue
            for x in sb.get("events") or []:
                comp = x["competitions"][0]
                t = {c["homeAway"]: c["team"] for c in comp["competitors"]}
                s1 = min(sim(names[e][0], t["home"].get("displayName", "")), 1) if "home" in t else 0
                s2 = sim(names[e][1], t["away"].get("displayName", "")) if "away" in t else 0
                kt = pd.Timestamp(x["date"]).tz_convert("UTC") if pd.Timestamp(x["date"]).tzinfo else pd.Timestamp(x["date"]).tz_localize("UTC")
                if s1 >= 0.75 and s2 >= 0.75 and abs((kt - st).total_seconds()) < 6 * 3600:
                    found = {"id": x["id"], "home_id": t["home"]["id"], "away_id": t["away"]["id"], "home": t["home"].get("displayName"), "away": t["away"].get("displayName"), "kick": x["date"]}
                    break
            if found: break
    if not found:
        rec["status"] = "no_espn_game" if e in names else "no_team_names"; out[e] = rec; continue
    s = get(f"{ESPN}/{lg}/summary?event={found['id']}")
    if not s:
        rec["status"] = "summary_failed"; rec["espn"] = found; out[e] = rec; continue
    goals = []
    for k in s.get("keyEvents") or []:
        if not k.get("scoringPlay") or k.get("shootout") or not k.get("wallclock"): continue
        w = k["wallclock"].replace("Z", "+00:00")
        if len(w) == 22 and w[-6] == "+" and w.count(":") == 2: w = w[:-6] + ":00+00:00"
        goals.append({"t": int(pd.Timestamp(w).timestamp()), "team_id": (k.get("team") or {}).get("id"), "text": (k.get("shortText") or k.get("text") or "")[:60], "clock": (k.get("clock") or {}).get("displayValue"),
                      "type": (k.get("type") or {}).get("text")})
    goals.sort(key=lambda x: x["t"])
    h = a = 0
    for g in goals:
        if g["team_id"] == found["home_id"]: h += 1
        else: a += 1
        g["after"] = [h, a]
    rec.update({"status": "ok", "espn": found, "goals": goals, "final_from_goals": [h, a]})
    out[e] = rec
json.dump(out, open(outp, "w"))
print("done", len(out), {k: sum(1 for v in out.values() if v["status"] == k) for k in set(v["status"] for v in out.values())}, flush=True)
