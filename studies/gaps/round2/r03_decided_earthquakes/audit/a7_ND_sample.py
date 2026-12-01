"""Audit RND2-03, part 7: hash-fixed sample (sha256 of cid, first 12 of each class, fixed before looking at any value) of N and D
windows; own decision times from events.csv. D: No decided at origin+30 of the first event of the UTC day with mag-0.2 >= bracket top
+ 0.05. N: buckets of 'how many M+ this week' (week Mon 00:00 ET .. +7 d), robust events mag >= T+0.2; '<=K'/exact N<=K' No at
origin+30 of the (K+1)-th robust event; 'more than K' Yes then. Run: python3 -I a7_ND_sample.py <data_dir>"""
import sys, re, hashlib
import pandas as pd
D = sys.argv[1]
E = pd.read_csv(f"{D}/events.csv"); E["t"] = pd.to_datetime(E.origin, utc=True, format="ISO8601")
L = pd.read_csv(f"{D}/labels.csv"); L = L[L.late == 0]
L["h"] = L.cid.map(lambda c: hashlib.sha256(c.encode()).hexdigest())
S = pd.concat([L[L.cls == "D"].sort_values("h").head(12), L[L.cls == "N"].sort_values("h").head(12)])
ok = 0; rows = []
for r in S.itertuples():
    q = r.question; st = pd.Timestamp(r.start); mine = None
    if r.cls == "D":
        day = pd.Timestamp(re.search(r"(\d{4}-\d\d-\d\d)", r.event).group(1), tz="UTC")
        ev = E[(E.t >= day) & (E.t < day + pd.Timedelta(days=1))].sort_values("t")
        if "under" in q.lower(): top = 5.25
        elif "or more" in q: top = 99
        else: top = float(re.search(r"be ([\d.]+) to ([\d.]+)", q).group(2)) + 0.05
        hit = ev[ev.pref_mag - 0.2 >= top - 1e-9]
        if r.label == "No" and len(hit): mine = max(hit.t.iloc[0] + pd.Timedelta(minutes=30), st)
    else:
        T = 5.5 if "5pt5" in r.event else 6.5
        w0 = pd.Timestamp(r.w0); w1 = pd.Timestamp(r.w1)
        ev = E[(E.t >= w0) & (E.t < w1)].sort_values("t"); rob = ev[ev.pref_mag >= T + 0.2]
        m1 = re.search(r"more than (\d+)", q); m2 = re.search(r"be (\d+) earthquakes?", q); m3 = re.search(r"≤(\d+)", q)
        K = int(m1.group(1)) if m1 else (int(m3.group(1)) if m3 else (int(m2.group(1)) if m2 else None))
        if K is not None and len(rob) > K and "robust count" in str(r.note):
            mine = max(rob.t.iloc[K] + pd.Timedelta(minutes=30), st)
        elif "window end" in str(r.note):
            mine = max(w1 + pd.Timedelta(hours=24), st)
    ex = pd.Timestamp(r.decision)
    good = mine is not None and abs((mine - ex).total_seconds()) < 1
    ok += good
    rows.append((r.cls, q[:60], r.label, str(ex)[:19], str(mine)[:19] if mine is not None else None, good))
for x in rows: print(x)
print("decision time reproduced:", ok, "of", len(S))
