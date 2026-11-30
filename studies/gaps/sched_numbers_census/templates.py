"""Print title templates of enumerated events (metadata only)."""
import gzip, json, re, sys, collections
d = json.load(gzip.open(f"/home/user/polymarket-lab/data/gaps_sched_census/events_{sys.argv[1]}.json.gz"))
c = collections.Counter(); vol = collections.Counter()
MON = r'(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)'
for e in d:
    t = re.sub(r'\d+', '#', (e['title'] or '').lower())
    t = re.sub(MON, '<m>', t)
    t = re.sub(r'(monday|tuesday|wednesday|thursday|friday|saturday|sunday)', '<d>', t)
    if 'up or down' in t: t = re.sub(r' - .*', ' - <window>', t)
    c[t] += 1; vol[t] += float(e.get('volume') or 0)
for t, n in sorted(c.items(), key=lambda x: -vol[x[0]])[: int(sys.argv[2])]:
    print(f"{n:5d} {vol[t]/1e3:10.0f}K  {t}")
