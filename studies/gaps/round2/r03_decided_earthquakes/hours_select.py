"""Greedy choice of at most 40 archive hours (NOTES_IMPL.frozen.md, "Books and the 40 hour files"): hour = hour of the decision time
of every labelled window (late = 0); each step takes the hour covering most uncovered windows, ties earlier hour. Writes
data/.../hours_plan.json and out/hours_plan.csv. Runs before any hour is fetched."""
import csv, json, collections
from datetime import datetime, timezone
D = "/home/user/polymarket-lab/data/r03_decided_earthquakes/"
OUT = "/home/user/polymarket-lab/studies/gaps/round2/r03_decided_earthquakes/out/"
rows = [r for r in csv.DictReader(open(D + "labels.csv")) if r["late"] == "0"]
hour = lambda r: datetime.fromisoformat(r["decision"]).astimezone(timezone.utc).strftime("%Y-%m-%dT%H")
by = collections.defaultdict(list)
for i, r in enumerate(rows):
    by[hour(r)].append(i)
unc = set(range(len(rows)))
plan = []
hs = dict(by)
while unc and len(plan) < 40:
    best = min(hs, key=lambda h: (-len(set(hs[h]) & unc), h))
    n = len(set(hs[best]) & unc)
    if n == 0: break
    plan.append((best, n)); unc -= set(hs[best])
print("windows", len(rows), "distinct hours", len(by), "planned", len(plan), "covered", len(rows) - len(unc))
print(collections.Counter(r["cls"] for r in rows))
json.dump([h for h, n in plan], open(D + "hours_plan.json", "w"))
reserve = sorted(set(by) - set(h for h, n in plan), key=lambda h: (-len(by[h]), h))
json.dump(reserve, open(D + "hours_reserve.json", "w"))
with open(OUT + "hours_plan.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["order", "hour", "windows_covered_new"]); [w.writerow([i + 1, h, n]) for i, (h, n) in enumerate(plan)]
print(plan[:15])
cls_by_hour = collections.Counter()
for h, n in plan:
    for i in by[h]: cls_by_hour[rows[i]["cls"]] += 1
print("covered by class", cls_by_hour)
