# Own replay of lead 2 for one archive hour, only markets whose entry window opens in that hour.
# usage: python3 -I replay.py <raw_hour_dir> <mylist.json> <hours.json> <out.jsonl>
import sys, os, glob, json, datetime as dt
import pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc
hd, ml, hj, outp = sys.argv[1:5]
tag = os.path.basename(hd.rstrip('/')); mine = json.load(open(ml)); cids = json.load(open(hj))[tag]
h0 = int(dt.datetime.strptime(tag, '%Y-%m-%dT%H').replace(tzinfo=dt.timezone.utc).timestamp() * 1000); h1 = h0 + 3600000
def tb(s): return int(s).to_bytes(32, 'big')
MK = {}; TOK = {}
for c in cids:
    m = mine[c]; y, n = tb(m['yes']), tb(m['no']); MK[bytes.fromhex(c[2:])] = c; TOK[y] = (c, 'Y'); TOK[n] = (c, 'N')
def lv(l): return {float(x['price']): float(x['size']) for x in (l or []) if float(x['size']) > 0}
op = pq.read_table(glob.glob(hd + '/*.opening_state.parquet')[0], columns=['market', 'asset_id', 'bids', 'asks', 'best_bid', 'best_ask', 'book_as_of', 'bba_as_of', 'book_source', 'derived'])
op = op.filter(pc.is_in(op['market'], value_set=pa.array(list(MK), pa.binary())))
OPEN = {}
OMETA = {}
for r in op.to_pylist():
    OPEN[r['asset_id']] = (lv(r['bids']), lv(r['asks']))
    OMETA[r['asset_id']] = dict(book_age_s=None if r['book_as_of'] is None else round(h0 / 1000 - r['book_as_of'].timestamp()), bba_age_s=None if r['bba_as_of'] is None else round(h0 / 1000 - r['bba_as_of'].timestamp()),
        src=r['book_source'], derived=r['derived'], obb=None if r['best_bid'] is None else float(r['best_bid']), obk=None if r['best_ask'] is None else float(r['best_ask']))
MSG = {}  # token -> list of (ro, recv, kind, payload)
RES = {}  # cid -> earliest receive time of market_resolved
BBA = {}  # token -> list (recv, ro, bb, bk)
LTP = {}  # cid -> list (recv, token, price, size, side)
cols = ['event_type', 'timestamp', 'recv_lag_ms', 'row_ordinal', 'market', 'asset_id', 'price', 'size', 'side', 'best_bid', 'best_ask', 'bids', 'asks']
for f in sorted(glob.glob(hd + f'/{tag}.*.parquet')):
    if 'opening_state' in f or 'x_market_index' in f: continue
    pf = pq.ParquetFile(f)
    for g in range(pf.num_row_groups):
        mcol = pf.read_row_group(g, columns=['market'])['market'].cast(pa.binary())
        mask = pc.is_in(mcol, value_set=pa.array(list(MK), pa.binary()))
        if not pc.any(mask).as_py(): continue
        t = pf.read_row_group(g, columns=cols).filter(mask)
        for r in t.to_pylist():
            et = r['event_type']; recv = int(r['timestamp'].timestamp() * 1000) + int(r['recv_lag_ms'] or 0); a = r['asset_id']; c = MK[r['market']]
            if et == 'market_resolved':
                RES[c] = min(RES.get(c, 1e18), recv); continue
            if a not in TOK: continue
            if et == 'book': MSG.setdefault(a, []).append((r['row_ordinal'], recv, 'S', (lv(r['bids']), lv(r['asks']))))
            elif et == 'price_change':
                MSG.setdefault(a, []).append((r['row_ordinal'], recv, 'C', (round(float(r['price']), 4), float(r['size']), r['side'] == 'BUY')))
            elif et == 'best_bid_ask':
                BBA.setdefault(a, []).append((recv, r['row_ordinal'], None if r['best_bid'] is None else float(r['best_bid']), None if r['best_ask'] is None else float(r['best_ask'])))
            elif et == 'last_trade_price':
                LTP.setdefault(c, []).append((recv, TOK[a][1], float(r['price']), float(r['size']), r['side']))
for v in MSG.values(): v.sort()
def book(a, q):
    b, k = (dict(OPEN[a][0]), dict(OPEN[a][1])) if a in OPEN else ({}, {})
    for ro, rv, kind, p in MSG.get(a, []):
        if rv > q: continue
        if kind == 'S': b, k = dict(p[0]), dict(p[1])
        else:
            d = b if p[2] else k
            if p[1] > 0: d[p[0]] = p[1]
            else: d.pop(p[0], None)
    return b, k
def no_asks(c, q, src):
    m = mine[c]; y, n = tb(m['yes']), tb(m['no'])
    if src == 'N': return book(n, q)[1]
    yb = book(y, q)[0]; return {round(1 - p, 4): s for p, s in yb.items()}
out = open(outp, 'a')
for c in cids:
    m = mine[c]; y, n = tb(m['yes']), tb(m['no'])
    st = int(dt.datetime.fromisoformat(m['start']).timestamp() * 1000); w0, w1 = st - 6 * 3600000, st - 300000
    src = 'N' if len(MSG.get(n, [])) >= len(MSG.get(y, [])) and (MSG.get(n) or n in OPEN) else 'Y'
    if not MSG.get(n) and not MSG.get(y): src = 'N' if n in OPEN else 'Y'
    rec = dict(tag=tag, cid=c, q=m['q'][:80], src=src, nmsg_y=len(MSG.get(y, [])), nmsg_n=len(MSG.get(n, [])), status='no_trigger_in_hour')
    q = w0
    while q <= w1 and q < h1:
        if c in RES and RES[c] <= q: rec['status'] = 'resolved_before'; break
        A = no_asks(c, q, src)
        if A:
            best = min(A)
            if 0.5 - 1e-9 <= best <= 0.95 + 1e-9:
                rec.update(poll=q, ask_trigger=best)
                # cross-check with the other token and with the recorded best_bid_ask row
                other = 'Y' if src == 'N' else 'N'
                Ao = no_asks(c, q, other); rec['ask_other_token'] = min(Ao) if Ao else None
                tok = n if src == 'N' else y
                rows = [x for x in BBA.get(tok, []) if x[0] <= q]
                if rows:
                    x = max(rows, key=lambda z: (z[0], z[1])); bb, bk = book(tok, q)
                    rec['rec_bba'] = [x[2], x[3]]; rec['rep_bba'] = [max(bb) if bb else None, min(bk) if bk else None]
                bb, bk = book(tok, q); rec['rep_spread'] = (min(bk) - max(bb)) if bb and bk else None
                rec['open_meta'] = OMETA.get(tok)
                nx = [x for x in BBA.get(tok, []) if q < x[0] <= q + 600000]
                if nx:
                    x = min(nx, key=lambda z: (z[0], z[1])); b2, k2 = book(tok, x[0])
                    rec['next_bba'] = dict(dt_s=(x[0] - q) / 1000, rec=[x[2], x[3]], rep=[max(b2) if b2 else None, min(k2) if k2 else None])
                tf = q + 2000
                if c in RES and RES[c] <= tf: rec['status'] = 'missed_resolved'; break
                F = no_asks(c, tf, src); left = 10.0; sh = 0.0; fee = 0.0
                for p in sorted(F):
                    if p > 0.95 + 1e-9 or left <= 1e-9: break
                    take = min(F[p], left / p); sh += take; left -= take * p; fee += 0.01 * p * (1 - p) * take
                notional = 10.0 - left
                rec.update(fill_ask=min(F) if F else None, shares=sh, notional=notional, fee=fee, cost=notional + fee,
                           avg=notional / sh if sh else None,
                           status='filled' if sh >= float(m['mos'] or 5) else ('missed' if sh == 0 else 'below_min'))
                rec['prints_pm10s'] = [(x[0] - q, x[1], x[2], x[3]) for x in LTP.get(c, []) if q - 10000 <= x[0] <= q + 12000]
                op_ = json.loads(m['op'] or '[]'); rec['no_won'] = 1.0 if op_ == ['0', '1'] else (0.0 if op_ == ['1', '0'] else None)
                if rec['status'] == 'filled' and rec['no_won'] is not None: rec['result'] = sh * rec['no_won'] - rec['cost']
                break
        q += 60000
    out.write(json.dumps(rec) + '\n')
print(tag, len(cids), 'markets', sum(1 for _ in MSG), 'tokens with msgs', len(OPEN), 'open tokens')
# replay quality: replayed best bid/ask at the receive time of every recorded best_bid_ask row of these tokens
ok = tot = 0
for a, rows in BBA.items():
    for rv, ro, bb, bk in rows:
        b, k = book(a, rv)
        rb = max(b) if b else None; rk = min(k) if k else None
        tot += 1; ok += (rb == bb or (rb is not None and bb is not None and abs(rb - bb) < 1e-6)) and (rk == bk or (rk is not None and bk is not None and abs(rk - bk) < 1e-6))
open(outp + '.gate', 'a').write(json.dumps(dict(tag=tag, rows=tot, match=ok)) + '\n')
print('bba rows', tot, 'match', ok)
def book_ro(a, ro_max):
    b, k = (dict(OPEN[a][0]), dict(OPEN[a][1])) if a in OPEN else ({}, {})
    for ro, rv, kind, p in MSG.get(a, []):
        if ro > ro_max: break
        if kind == 'S': b, k = dict(p[0]), dict(p[1])
        else:
            d = b if p[2] else k
            if p[1] > 0: d[p[0]] = p[1]
            else: d.pop(p[0], None)
    return b, k
ok2 = tot2 = 0
for a, rows in BBA.items():
    for rv, ro, bb, bk in rows:
        b, k = book_ro(a, ro); rb = max(b) if b else None; rk = min(k) if k else None
        tot2 += 1; ok2 += (rb == bb or (rb is not None and bb is not None and abs(rb - bb) < 1e-6)) and (rk == bk or (rk is not None and bk is not None and abs(rk - bk) < 1e-6))
open(outp + '.gate2', 'a').write(json.dumps(dict(tag=tag, rows=tot2, match=ok2)) + '\n')
print('bba rows (stream order)', tot2, 'match', ok2)
