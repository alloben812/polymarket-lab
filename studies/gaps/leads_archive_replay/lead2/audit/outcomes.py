# Compare the author's no_won with own gamma outcomePrices for every filled ticket.
import json, csv, sys, collections
mine = json.load(open(sys.argv[1])); T = [r for r in csv.DictReader(open(sys.argv[2])) if r['grid'] == '0' and r['status'] == 'filled']
c = collections.Counter(); bad = []
for r in T:
    op = json.loads(mine[r['cid']]['op'] or '[]')
    mw = None if op not in (['0', '1'], ['1', '0']) else (1.0 if op == ['0', '1'] else 0.0)
    aw = None if r['no_won'] == '' else float(r['no_won'])
    c[(aw == mw)] += 1
    if aw != mw: bad.append((r['question'], op, r['no_won']))
print(c, bad[:5])
mos = collections.Counter(str(mine[r['cid']]['mos']) for r in T); print('orderMinSize', mos)
cl = sum(1 for r in T if not mine[r['cid']]['closed']); print('filled markets without closedTime', cl)
