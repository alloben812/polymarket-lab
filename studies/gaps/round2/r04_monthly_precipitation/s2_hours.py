"""Hour plan (NOTES_IMPL.md + NOTES_ADDENDUM.md): windows from labels.json; tier 1 CLM decision hours with an open window, greedy cover of dead windows,
then round-robin extension (hour after the decision hour, k = 1, 2, ...) up to 40."""
import json, csv, datetime as dt
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
L = json.load(open(D + "labels.json"))
legs = {r["mid"]: r for r in csv.DictReader(open(D + "legs.csv"))}
def P(s): return dt.datetime.fromisoformat(s.replace(" ", "T").replace("+00", "+00:00")) if s else None
W = []
for key, ev in L.items():
    info = ev["info"]
    for l in ev["legs"]:
        close = P(legs[l["mid"]]["closedTime"]) if legs[l["mid"]]["closedTime"] else None
        if l["clm_winner"] and info["clm_first_t"]:
            t = P(info["clm_first_t"]) + dt.timedelta(minutes=10)
            W.append(dict(kind="winner", ev=key, mid=l["mid"], title=l["title"], t=t, close=close))
        if l["dead_t"]:
            t = P(l["dead_t"]) + dt.timedelta(minutes=10)
            W.append(dict(kind="dead", ev=key, mid=l["mid"], title=l["title"], t=t, close=close))
open_w = [w for w in W if w["close"] is None or w["t"] < w["close"]]
closed_w = [w for w in W if not (w["close"] is None or w["t"] < w["close"])]
hr = lambda t: t.replace(minute=0, second=0, microsecond=0)
plan = []
for w in sorted([w for w in open_w if w["kind"] == "winner"], key=lambda w: w["t"]):
    if hr(w["t"]) not in plan: plan.append(hr(w["t"]))
tier1 = list(plan)
cov = set(id(w) for w in open_w if hr(w["t"]) in plan)
rest = [w for w in open_w if id(w) not in cov]
while rest:
    cnt = {}
    for w in rest: cnt[hr(w["t"])] = cnt.get(hr(w["t"]), 0) + 1
    h = sorted(cnt, key=lambda h: (-cnt[h], h))[0]
    plan.append(h); rest = [w for w in rest if hr(w["t"]) != h]
core = list(plan)
order = sorted(open_w, key=lambda w: (w["kind"] != "winner", w["t"]))
k = 1
while len(plan) < 40 and k < 60:
    for w in order:
        h = hr(w["t"]) + dt.timedelta(hours=k)
        if len(plan) >= 40: break
        if (w["close"] is None or h < w["close"]) and h not in plan and h <= dt.datetime(2026, 11, 30, 23, tzinfo=dt.timezone.utc):
            plan.append(h)
    k += 1
tag = lambda h: h.strftime("%Y-%m-%dT%H")
json.dump(dict(plan=[tag(h) for h in plan], tier1=[tag(h) for h in tier1], core=[tag(h) for h in core],
               windows=[dict(kind=w["kind"], ev=w["ev"], mid=w["mid"], title=w["title"], t=w["t"].isoformat(), close=w["close"].isoformat() if w["close"] else None) for w in W],
               closed_before=[dict(kind=w["kind"], ev=w["ev"], title=w["title"], t=w["t"].isoformat(), close=w["close"].isoformat() if w["close"] else None) for w in closed_w]), open(D + "hours_plan.json", "w"), indent=1)
print("windows", len(W), "open", len(open_w), "closed before decision", len(closed_w))
print("tier1", [tag(h) for h in tier1]); print("core", len(core), [tag(h) for h in core]); print("plan", len(plan)); print([tag(h) for h in plan])
for w in closed_w: print("closed-before", w["kind"], w["ev"], w["title"], w["t"], w["close"])
