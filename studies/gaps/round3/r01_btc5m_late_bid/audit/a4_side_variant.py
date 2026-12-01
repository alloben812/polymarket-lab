"""Side check sensitivity on one hour (information only): taker-side exact-best share with the book replayed
(i) from rows received before the trade's receive time (as frozen), (ii) from rows with venue timestamp < the
trade's venue timestamp. Memory-lean: decimals cast to float, ids to dictionary codes."""
import sys, json, datetime as dt, collections
import pyarrow.parquet as pq, pyarrow as pa, pyarrow.compute as pc
import numpy as np
crypto, tag = sys.argv[1:3]
h = int(dt.datetime.strptime(tag, '%Y-%m-%dT%H').replace(tzinfo=dt.timezone.utc).timestamp())
mk = {}
for l in open('/home/user/polymarket-lab/data/leads_archive_replay/lead1/markets.jsonl'):
    r = json.loads(l)
    if not r.get('slug'): continue
    t0 = int(r['slug'].rsplit('-', 1)[1])
    if h <= t0 < h + 3600: mk[bytes.fromhex(r['cid'][2:])] = (t0, int(r['tokens'][r['outcomes'].index('Up')]).to_bytes(32, 'big'))
keys = pa.array(list(mk), pa.binary()); ups = pa.array([v[1] for v in mk.values()], pa.binary())
pf = pq.ParquetFile(crypto); parts = []
for i in range(pf.num_row_groups):
    t = pf.read_row_group(i, columns=['event_type', 'timestamp', 'market', 'asset_id', 'price', 'size', 'side', 'recv_lag_ms', 'row_ordinal', 'bids', 'asks'])
    t = t.filter(pc.and_(pc.is_in(pc.cast(t.column('market'), pa.binary()), value_set=keys), pc.is_in(pc.cast(t.column('asset_id'), pa.binary()), value_set=ups)))
    t = t.filter(pc.is_in(pc.cast(t.column('event_type'), pa.string()), value_set=pa.array(['book', 'price_change', 'last_trade_price'])))
    parts.append(t)
t = pa.concat_tables(parts); del parts
ev = pc.cast(t.column('event_type'), pa.string()).to_numpy(zero_copy_only=False)
ts = pc.cast(t.column('timestamp'), pa.int64()).to_numpy()
ts = ts // 1000 if ts.max() > 1e14 else ts
recv = ts + t.column('recv_lag_ms').to_numpy()
ro = t.column('row_ordinal').to_numpy()
mkt = pc.cast(t.column('market'), pa.binary()).to_pylist()
price = pc.cast(t.column('price'), pa.float64()).to_numpy(zero_copy_only=False)
size = pc.cast(t.column('size'), pa.float64()).to_numpy(zero_copy_only=False)
side = t.column('side').to_pylist()
bidsl = t.column('bids'); asksl = t.column('asks')
book_idx = np.where(ev == 'book')[0]
books = {int(i): ([(float(x['price']), float(x['size'])) for x in (bidsl[int(i)].as_py() or [])], [(float(x['price']), float(x['size'])) for x in (asksl[int(i)].as_py() or [])]) for i in book_idx}
del t, bidsl, asksl
res = collections.Counter()
for cid in mk:
    idx = np.array([i for i in range(len(ev)) if mkt[i] == cid])
    if len(idx) == 0: continue
    for mode in ('recv', 'venue'):
        bids, asks = {}, {}
        if mode == 'recv':  # trades first at equal recv, so state = rows received strictly before
            key = np.lexsort((ro[idx], ts[idx], (ev[idx] != 'last_trade_price').astype(int), recv[idx]))
        else:  # venue order; trades first at equal venue ts, so state = rows with ts strictly earlier
            key = np.lexsort((ro[idx], (ev[idx] != 'last_trade_price').astype(int), ts[idx]))
        for j in idx[key]:
            e = ev[j]
            if e == 'book':
                b, a = books[int(j)]; bids = dict(b); asks = dict(a)
            elif e == 'price_change':
                (bids if side[j] == 'BUY' else asks)[price[j]] = size[j]
            else:
                bb = max((p for p, s in bids.items() if s > 0), default=None); ba = min((p for p, s in asks.items() if s > 0), default=None)
                ref = ba if side[j] == 'BUY' else bb
                if ref is None: res[(mode, 'empty')] += 1; continue
                res[(mode, 'n')] += 1; res[(mode, 'exact')] += abs(price[j] - ref) < 1e-6
for mode in ('recv', 'venue'):
    print(mode, res[(mode, 'exact')], res[(mode, 'n')], res[(mode, 'exact')] / max(res[(mode, 'n')], 1), 'empty', res[(mode, 'empty')])
import resource; print('maxrss MB', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
