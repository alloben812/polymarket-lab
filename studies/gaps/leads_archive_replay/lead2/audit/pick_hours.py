# Pick audit hours: window-start hours (start - 6 h) of events in the author's market list, sorted by sha1(hour tag).
import csv, sys, hashlib, datetime as dt
rows = list(csv.DictReader(open(sys.argv[1])))
hrs = {}
for r in rows:
    s = dt.datetime.fromisoformat(r['start'])
    w = s - dt.timedelta(hours=6)
    tag = w.strftime('%Y-%m-%dT%H')
    hrs.setdefault(tag, set()).add(r['event'])
order = sorted(hrs, key=lambda t: hashlib.sha1(t.encode()).hexdigest())
for t in order[:20]:
    print(t, hashlib.sha1(t.encode()).hexdigest()[:10], len(hrs[t]))
