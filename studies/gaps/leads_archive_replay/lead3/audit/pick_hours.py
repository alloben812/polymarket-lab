"""Hour choice, fixed before reading any author per-hour result: the hour [endDate-3600, endDate) of markets that
resolve at 12:00 ET (15 UTC on EDT days to 2026-11-01, 16 UTC from 2026-11-02), days 2026-08-18..2026-11-29;
sorted by sha1(tag); the first 12, plus the two hours of the author's verdict sample (2026-08-18T15, 2026-08-19T15)."""
import hashlib, datetime as dt
d = dt.date(2026, 8, 18); tags = []
while d <= dt.date(2026, 11, 29):
    hh = 15 if d <= dt.date(2026, 11, 1) else 16
    tags.append(f"{d.isoformat()}T{hh:02d}"); d += dt.timedelta(days=1)
s = sorted(tags, key=lambda t: hashlib.sha1(t.encode()).hexdigest())
pick = s[:12]
for t in ["2026-08-18T15", "2026-08-19T15"]:
    if t not in pick: pick.append(t)
for t in pick: print(t, hashlib.sha1(t.encode()).hexdigest()[:10])
