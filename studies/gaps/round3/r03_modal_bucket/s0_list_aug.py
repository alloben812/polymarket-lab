"""Step 0: candidates ending 2026-08-01..08-24. The markets/keyset listing of s1_list.py is capped at 100 rows per page (about 45
requests a day at one request per 2 s; /events/keyset without a tag about 30), so the closed listing for Aug 1-24 is read through gamma
/events/keyset with tag_slug in (tweets-markets, weather), volume_min 500, closed=true, event endDate in 08-01..08-24 (events come whole
with all their markets). Economics is not listed for August: the release calendar starts 2026-09-01, so no August economics ladder can match it. Slim market rows are written in the layout of
calibration_map/listing (volume >= 500 per market, tags = event tags); candidate events (economics/counters/weather by classify(),
negRisk) are saved whole to data/r03_modal_bucket/events/. NOTE: outcomePrices are stored in the raw event but not read until the
entries of a period are written."""
import gzip, json, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "studies/gaps/calibration_map"))
from net import request, DATA
from pmlab import gamma
import common

G = "https://gamma-api.polymarket.com"
DIR = DATA / "listing"
EVD = DATA / "events"


def jf(v):
    return gamma.jfield(v)


def slim(m, ev, tags):
    fs = m.get("feeSchedule") or {}
    mm = {"slug": m.get("slug"), "tags": [{"slug": t} for t in tags]}
    return {"slug": m.get("slug"), "cid": m.get("conditionId"), "endDate": m.get("endDate"), "closedTime": m.get("closedTime"),
            "startDate": m.get("startDate"), "gameStartTime": m.get("gameStartTime"), "eventStartTime": m.get("eventStartTime"),
            "vol": m.get("volumeNum"), "outcomes": jf(m.get("outcomes")), "tokens": jf(m.get("clobTokenIds")), "op": jf(m.get("outcomePrices")),
            "sportsMarketType": m.get("sportsMarketType"), "tags": tags, "family": gamma.family(mm), "event": ev.get("slug"),
            "negRisk": m.get("negRisk"), "feeRate": fs.get("rate"), "uma": m.get("umaResolutionStatus"), "groupItemTitle": m.get("groupItemTitle")}


def save_event(ev):
    p = EVD / (ev["slug"] + ".json.gz")
    with gzip.open(str(p) + ".tmp", "wt") as f:
        json.dump(ev, f)
    os.replace(str(p) + ".tmp", p)


def main():
    path = DIR / "2026-08-01_to_08-24_tagged.jsonl.gz"
    if path.exists():
        print("exists"); return
    rows, seen = [], set()
    for tag in ("tweets-markets", "weather"):
        cursor, nev = None, 0
        while True:
            q = (f"{G}/events/keyset?limit=100&closed=true&tag_slug={tag}&volume_min=500"
                 f"&end_date_min=2026-08-01T00:00:00Z&end_date_max=2026-08-24T23:59:59Z")
            if cursor:
                q += f"&after_cursor={cursor}"
            r = request(q)
            evs = r.get("events") or []
            for ev in evs:
                if ev["slug"] in seen:
                    continue
                seen.add(ev["slug"])
                nev += 1
                tags = [t.get("slug") for t in (ev.get("tags") or []) if t.get("slug")]
                keep = False
                for m in ev.get("markets") or []:
                    if (m.get("volumeNum") or 0) < 500:
                        continue
                    s_ = slim(m, ev, tags)
                    rows.append(s_)
                    fam, _, _ = common.classify(s_)
                    if fam in ("counters", "weather-temp") and m.get("negRisk"):
                        keep = True
                if keep:
                    save_event(ev)
            cursor = r.get("next_cursor")
            print(tag, "events so far", nev, flush=True)
            if not cursor or not evs:
                break
    tmp = str(path) + ".tmp"
    with gzip.open(tmp, "wt") as f:
        for x in rows:
            f.write(json.dumps(x) + "\n")
    os.replace(tmp, path)
    print("DONE rows", len(rows), flush=True)


if __name__ == "__main__":
    main()
