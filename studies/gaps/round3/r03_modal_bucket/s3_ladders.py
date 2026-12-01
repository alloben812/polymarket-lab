"""Step 3 (no price): the ladder list. Reads the whole events saved by s0/s2, applies the ladder test, writes ladders.csv with
family, period, P, T for H=24 h and 6 h, number of markets, status; markets.csv (one row per bucket: yes/no token, title, order key;
no outcomePrices); the counter window check on 10 tune events. Outcomes (outcomePrices) are NOT read here."""
import csv, hashlib, re, sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lib import *

MON = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}


def main():
    cand = [r for r in csv.DictReader(open(HERE / "candidates.csv")) if r["sample"] == "1"]
    lad, mk = [], []
    for r in cand:
        p = EVD / (r["event"] + ".json.gz")
        row = {"family": r["family"], "event": r["event"], "period": r["period"], "P": r["P"], "calendar_id": r["calendar_id"], "tier": r["tier"],
               "n_markets": "", "status": "", "T24": int(r["P"]) - H24, "T6": int(r["P"]) - H6}
        if not p.exists():
            row["status"] = "event_not_fetched"
            lad.append(row)
            continue
        ev = load_event(r["event"])
        ms = ev.get("markets") or []
        row["n_markets"] = len(ms)
        neg = bool(ev.get("negRisk")) or any(m.get("negRisk") for m in ms)
        binary = all(jl(m.get("outcomes")) in (["Yes", "No"], ["No", "Yes"]) for m in ms)
        if not neg:
            row["status"] = "not_negrisk"
        elif len(ms) < 3:
            row["status"] = "fewer_than_3_markets"
        elif not binary:
            row["status"] = "not_all_binary"
        else:
            row["status"] = "ladder"
            for m in ms:
                oc = jl(m.get("outcomes"))
                toks = jl(m.get("clobTokenIds"))
                yi = oc.index("Yes")
                ok = order_key(m.get("groupItemTitle"))
                mk.append({"event": r["event"], "cid": m.get("conditionId"), "slug": m.get("slug"), "title": m.get("groupItemTitle"),
                           "thr": m.get("groupItemThreshold"), "yes_token": toks[yi] if toks and len(toks) == 2 else "", "yes_index": yi,
                           "cls": "" if ok is None else ok[0], "num": "" if ok is None else ok[1]})
        lad.append(row)
    cols = ["family", "event", "period", "P", "T24", "T6", "n_markets", "status", "calendar_id", "tier"]
    with open(HERE / "ladders.csv", "w", newline="") as f:
        w = csv.DictWriter(f, cols); w.writeheader()
        for row in lad:
            w.writerow({k: row[k] for k in cols})
    mc = ["event", "cid", "slug", "title", "thr", "yes_token", "yes_index", "cls", "num"]
    with open(HERE / "markets.csv", "w", newline="") as f:
        w = csv.DictWriter(f, mc); w.writeheader()
        w.writerows(mk)
    import collections
    c = collections.Counter((r["family"], r["period"], r["status"]) for r in lad)
    for k, v in sorted(c.items()):
        print(k, v)
    # counters window check: first 10 tune counter events by sha1(slug)
    cs = sorted([r for r in lad if r["family"] == "counters" and r["period"] == "tune" and r["status"] == "ladder"], key=lambda r: hashlib.sha1(r["event"].encode()).hexdigest())[:10]
    out = []
    for r in cs:
        ev = load_event(r["event"])
        d = ev.get("description") or ""
        m = re.search(r"(?:to|and)\s+([A-Z][a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})?\s*,?\s*(\d{1,2})(?::(\d\d))?\s*([AP]M)\s*(ET|EST|EDT)?", d)
        res = {"event": r["event"], "endDate_P": datetime.utcfromtimestamp(int(r["P"])).strftime("%Y-%m-%d %H:%M")}
        if m:
            mo, day, yr, hh, mm_, ap = m.group(1), int(m.group(2)), int(m.group(3) or 2026), int(m.group(4)), int(m.group(5) or 0), m.group(6)
            hh = hh % 12 + (12 if ap == "PM" else 0)
            if mo.lower() in MON:
                loc = datetime(yr, MON[mo.lower()], day, hh, mm_, tzinfo=ZoneInfo("America/New_York"))
                u = loc.timestamp()
                res["rules_end_utc"] = datetime.utcfromtimestamp(u).strftime("%Y-%m-%d %H:%M")
                res["match"] = int(abs(u - int(r["P"])) < 1)
            else:
                res["match"] = "unparsed"
        else:
            res["match"] = "unparsed"
            res["text"] = d[:160].replace("\n", " ")
        out.append(res)
    with open(HERE / "out" / "counter_window_check.csv", "w", newline="") as f:
        cols = ["event", "endDate_P", "rules_end_utc", "match", "text"]
        w = csv.DictWriter(f, cols); w.writeheader()
        for o in out:
            w.writerow({k: o.get(k, "") for k in cols})
    print(*[ (o['event'][:45], o['endDate_P'], o.get('rules_end_utc'), o['match']) for o in out], sep="\n")


if __name__ == "__main__":
    main()
