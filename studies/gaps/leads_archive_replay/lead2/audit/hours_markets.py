# For each audit hour: markets whose entry window starts in that hour (own list). Writes JSON {tag: [cid,...]}.
import json, sys, datetime as dt, hashlib
mine = json.load(open(sys.argv[1])); n = int(sys.argv[3])
H = {}
for c, m in mine.items():
    w0 = dt.datetime.fromisoformat(m['start']) - dt.timedelta(hours=6)
    H.setdefault(w0.strftime('%Y-%m-%dT%H'), []).append(c)
order = sorted(H, key=lambda t: hashlib.sha1(t.encode()).hexdigest())[:n]
json.dump({t: H[t] for t in order}, open(sys.argv[2], 'w'))
for t in order: print(t, len(H[t]))
