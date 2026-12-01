"""Step 0 (protocol): share of events whose preferred magnitude crossed a market threshold between its first and final value.
First value = the magnitude object of the event with the earliest creationTime in the FDSN pull (includeallmagnitudes=true);
final value = the preferred magnitude. Events with a single magnitude object cannot show a revision (counted as no crossing)."""
import csv, collections, statistics, json
D = "/home/user/polymarket-lab/data/r03_decided_earthquakes/"
OUT = "/home/user/polymarket-lab/studies/gaps/round2/r03_decided_earthquakes/out/"
TH_LADDER = [5.5, 6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0]
TH_DAILY = [5.3, 5.5, 5.7, 5.9, 6.1]
m = list(csv.DictReader(open(D + "magnitudes.csv")))
ev = {r["eid"]: r for r in csv.DictReader(open(D + "events.csv"))}
by = collections.defaultdict(list)
for r in m:
    by[r["eid"]].append(r)
def crossed(a, b, ths):
    return [t for t in ths if (a >= t) != (b >= t)]
res = {}
for name, ths in (("ladder", TH_LADDER), ("daily", TH_DAILY), ("all", sorted(set(TH_LADDER + TH_DAILY)))):
    n = n_multi = n_rev = n_cross = 0
    delays = []
    rows = []
    for eid, v in by.items():
        n += 1
        pref = [r for r in v if r["is_pref"] == "1"][0]
        first = min(v, key=lambda r: r["created"])
        if len(v) > 1:
            n_multi += 1
        a, b = float(first["mag"]), float(pref["mag"])
        if a != b:
            n_rev += 1
        c = crossed(a, b, ths)
        if c:
            n_cross += 1
            from datetime import datetime
            f = lambda s: datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ")
            dt_h = (f(pref["created"]) - f(first["created"])).total_seconds() / 3600
            delays.append(dt_h)
            rows.append((eid, ev[eid]["origin"], first["mag"], first["mtype"], first["created"], pref["mag"], pref["mtype"], pref["created"], round(dt_h, 1), c))
    res[name] = dict(events=n, with_several_magnitudes=n_multi, first_ne_final=n_rev, crossed=n_cross, share=round(n_cross / n, 4),
                     delay_hours_median=(statistics.median(delays) if delays else None), delay_hours_max=(max(delays) if delays else None), delays=[round(x, 1) for x in delays])
    if name == "all":
        with open(OUT + "step0_crossings.csv", "w", newline="") as f:
            w = csv.writer(f); w.writerow(["eid", "origin", "first_mag", "first_type", "first_created", "final_mag", "final_type", "final_created", "hours_between", "thresholds_crossed"])
            for r in rows: w.writerow(list(r[:-1]) + [" ".join(map(str, r[-1]))])
json.dump(res, open(OUT + "step0.json", "w"), indent=1)
for k, v in res.items():
    print(k, {a: b for a, b in v.items() if a != "delays"})
