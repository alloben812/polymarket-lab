# Own market list from own gamma pull, rule filters of docs/forward-tests.md lead 2; compare with author's markets.csv.
import json, sys, re, csv, datetime as dt, collections
ev = json.load(open(sys.argv[1])); auth = {r['cid']: r for r in csv.DictReader(open(sys.argv[2]))}
P = ['this-week', 'this-month', 'headlines', 'week-of', 'by-', 'this-year', 'in-2026'] + ['in-' + m for m in
     ['january','february','march','april','may','june','july','august','september','october','november','december']]
def ts(s): return dt.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None
A0 = dt.datetime(2026, 8, 18, tzinfo=dt.timezone.utc); A1 = dt.datetime(2026, 11, 30, 6, tzinfo=dt.timezone.utc)
mine = {}; cnt = collections.Counter(); seen = set()
for e in ev:
    if e['id'] in seen: continue
    seen.add(e['id']); s = e.get('slug', '')
    typ = 'earnings' if 'earnings' in s else ('period' if any(p in s for p in P) else 'live')
    if typ == 'period': cnt['period'] += 1; continue
    st = ts(e.get('startTime')); cr = ts(e.get('creationDate') or e.get('createdAt'))
    if not st: cnt['nostart'] += 1; continue
    if (st - cr).total_seconds() < 3600: cnt['start<1h'] += 1; continue
    w0, w1 = st - dt.timedelta(hours=6), st - dt.timedelta(minutes=5)
    if not (w0 >= A0 and w1 < A1): cnt['outside'] += 1; continue
    cnt['events_in'] += 1
    for m in e.get('markets') or []:
        q = m.get('question', '')
        try: outs = json.loads(m.get('outcomes') or '[]')
        except Exception: outs = []
        if outs != ['Yes', 'No']: cnt['not_yesno'] += 1; continue
        if not re.search(r'["“”\'][^"“”]+["“”\']', q): cnt['noquote'] += 1; continue
        if re.search(r'\d+\+\s*times', q): cnt['ntimes'] += 1; continue
        tok = json.loads(m.get('clobTokenIds') or '[]')
        mine[m['conditionId']] = dict(cid=m['conditionId'], q=q, event=s, eid=e['id'], type=typ, start=st.isoformat(),
            yes=tok[0] if tok else '', no=tok[1] if len(tok) > 1 else '', op=m.get('outcomePrices'), mos=m.get('orderMinSize'),
            closed=m.get('closedTime'), cr=str(cr))
print(cnt, 'markets', len(mine), 'events', len({v['eid'] for v in mine.values()}))
a, b = set(auth), set(mine)
print('author', len(a), 'mine', len(b), 'both', len(a & b), 'only author', len(a - b), 'only mine', len(b - a))
for c in list(a - b)[:10]: print('  only author:', auth[c]['question'][:90], auth[c]['event'][:60])
for c in list(b - a)[:10]: print('  only mine:', mine[c]['q'][:90], mine[c]['event'][:60])
# start mismatch
mm = sum(1 for c in a & b if auth[c]['start'][:16] != mine[c]['start'][:16]); print('start mismatches', mm)
json.dump(mine, open(sys.argv[3], 'w'))
