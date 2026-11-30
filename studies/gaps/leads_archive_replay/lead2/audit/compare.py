# Compare own per-market replay with the author's tickets.csv (grid 0) and decisions_all.csv.
import json, csv, sys, collections, datetime as dt
M = [json.loads(l) for l in open(sys.argv[1])]
A = {r['cid']: r for r in csv.DictReader(open(sys.argv[2])) if r['grid'] == '0'}
c = collections.Counter(); diffs = []; agg = collections.defaultdict(float); dm = [0, 0]
for r in M:
    a = A.get(r['cid']); h1 = int(dt.datetime.strptime(r['tag'], '%Y-%m-%dT%H').replace(tzinfo=dt.timezone.utc).timestamp() * 1000) + 3600000
    if r['status'] == 'no_trigger_in_hour':
        ok = a is None or int(a['t_d']) >= h1; c[('no_trigger_in_hour', ok)] += 1
        if not ok: diffs.append((r['q'], 'mine none', a['status'], a['poll_time'], a['ask_trigger']))
        continue
    if r['status'] == 'resolved_before': c[('resolved_before', a is None)] += 1; continue
    if a is None: c[('author missing', r['status'])] += 1; diffs.append((r['q'], r['status'], r.get('poll'))); continue
    same = (int(a['t_d']) == r['poll'] and a['status'] == r['status'] and abs(float(a['ask_trigger']) - r['ask_trigger']) < 1e-6
            and (r['status'] != 'filled' or (abs(float(a['shares']) - r['shares']) < 1e-3 and abs(float(a['cost']) - r['cost']) < 1e-3
            and abs(float(a['fee']) - r['fee']) < 1e-3 and (a['no_won'] == '' and r['no_won'] is None or float(a['no_won']) == r['no_won']))))
    c[('decision', same)] += 1
    if not same: diffs.append((r['q'], 'mine', r['status'], r['poll'], r['ask_trigger'], r.get('shares'), r.get('cost'), 'author', a['status'], a['t_d'], a['ask_trigger'], a['shares'], a['cost']))
    if r['status'] == 'filled' and r.get('result') is not None:
        agg['mine'] += r['result']; agg['author'] += float(a['result']); agg['n'] += 1; agg['fee_m'] += r['fee']; agg['fee_a'] += float(a['fee'])
    if r.get('rec_bba'):
        dm[1] += 1; dm[0] += r['rec_bba'] == r['rep_bba'] or all(x is not None and y is not None and abs(x - y) < 1e-6 for x, y in zip(r['rec_bba'], r['rep_bba']))
    if r.get('ask_other_token') is not None and abs(r['ask_other_token'] - r['ask_trigger']) > 1e-6: c['other token disagrees'] += 1
print(c); print(dict(agg)); print('decision-moment replay vs recorded row', dm)
for d in diffs: print(d)
print('hours', len({r['tag'] for r in M}), 'hours with a decision', len({r['tag'] for r in M if r['status'] in ('filled', 'missed', 'below_min')}),
      'decisions', sum(r['status'] in ('filled', 'missed', 'below_min') for r in M))
