# Independent audit replay of one hour. usage: python3 -I repro.py <tag> <raw_root> <markets.parquet> <out.csv>
import sys, os, glob, bisect, csv, datetime as dt
import numpy as np, pandas as pd, pyarrow as pa, pyarrow.parquet as pq, pyarrow.compute as pc

TAG, RAW, MKT, OUT = sys.argv[1:5]
H0 = dt.datetime.strptime(TAG, '%Y-%m-%dT%H').replace(tzinfo=dt.timezone.utc)
ms = lambda d: int(d.timestamp() * 1000)
T0 = ms(H0); HOUR = 3600_000
def tagof(k):
    return (H0 + dt.timedelta(hours=k)).strftime('%Y-%m-%dT%H')

mk = pd.read_parquet(MKT)
tok2 = {}
for r in mk.itertuples():
    tok2[int(r.token0).to_bytes(32, 'big')] = (r.slug, 0)
    tok2[int(r.token1).to_bytes(32, 'big')] = (r.slug, 1)
cid2 = {bytes.fromhex(r.cid[2:]): r.slug for r in mk.itertuples()}
info = mk.set_index('slug')
COLS = ['event_type', 'timestamp', 'market', 'asset_id', 'bids', 'asks', 'best_bid', 'best_ask', 'price', 'size', 'side',
        'winning_asset_id', 'recv_lag_ms', 'row_ordinal']

def load(k):
    d = os.path.join(RAW, tagof(k))
    fs = sorted(glob.glob(os.path.join(d, '*.sports.parquet')) + glob.glob(os.path.join(d, '*.sports.p*.parquet')))
    if not fs:
        return None
    parts = []
    toks = pa.array(list(tok2.keys()), pa.binary()); cids = pa.array(list(cid2.keys()), pa.binary())
    for f in fs:
        bs = []
        for bt in pq.ParquetFile(f).iter_batches(batch_size=500_000, columns=COLS):
            a = bt.column('asset_id').cast(pa.binary()); m = bt.column('market').cast(pa.binary())
            keep = pc.or_kleene(pc.fill_null(pc.is_in(a, value_set=toks), False), pc.fill_null(pc.is_in(m, value_set=cids), False))
            bt = bt.filter(keep)
            if not len(bt):
                continue
            tb = pa.Table.from_batches([bt])
            tb = tb.cast(pa.schema([(fl.name, pa.binary() if fl.name in ('asset_id', 'market') else (pa.string() if fl.name == 'event_type' else (pa.float64() if pa.types.is_decimal(fl.type) else fl.type))) for fl in bt.schema]))
            et = tb.column('event_type')
            if k == -1:
                tb = tb.filter(pc.equal(et, 'last_trade_price'))
            else:
                tb = tb.filter(pc.not_equal(et, 'tick_size_change'))
            if k == 1:
                rv = pc.add(tb.column('timestamp').cast(pa.int64()), tb.column('recv_lag_ms'))
                tb = tb.filter(pc.less(rv, T0 + HOUR + 1000_000))
            bs.append(tb)
        t = pa.concat_tables(bs)
        del bs
        t = t.set_column(t.schema.get_field_index('asset_id'), 'asset_id', t.column('asset_id').cast(pa.binary()))
        t = t.set_column(t.schema.get_field_index('market'), 'market', t.column('market').cast(pa.binary()))
        t = t.set_column(t.schema.get_field_index('event_type'), 'event_type', t.column('event_type').cast(pa.string()))
        parts.append(t)
    t = pa.concat_tables(parts)
    df = t.to_pandas()
    df['ts'] = df['timestamp'].astype('datetime64[ms, UTC]').astype('int64')
    df['recv'] = df['ts'] + df['recv_lag_ms']
    df['slug'] = [tok2[a][0] if a in tok2 else cid2.get(m) for a, m in zip(df['asset_id'], df['market'])]
    df['tokn'] = [tok2[a][1] if a in tok2 else -1 for a in df['asset_id']]
    return df

def load_open(k):
    d = os.path.join(RAW, tagof(k))
    fs = glob.glob(os.path.join(d, '*.opening_state.parquet'))
    if not fs:
        return None
    t = pq.read_table(fs[0], columns=['asset_id', 'bids', 'asks'])
    a = t.column('asset_id').cast(pa.binary())
    t = t.filter(pc.fill_null(pc.is_in(a, value_set=pa.array(list(tok2.keys()), pa.binary())), False))
    out = {}
    for r in t.to_pylist():
        out[bytes(r['asset_id'])] = ({round(float(x['price']), 4): float(x['size']) for x in (r['bids'] or [])},
                                     {round(float(x['price']), 4): float(x['size']) for x in (r['asks'] or [])})
    return out

R = {k: load(k) for k in (-1, 0, 1)}
OPEN = {k: load_open(k) for k in (0, 1)}
allr = pd.concat([x for x in R.values() if x is not None], ignore_index=True)
allr = allr[allr['slug'].notna()]
D_LIST = [1, 2, 5, 10]
_C = {}
def SUB(k, slug):
    if k not in _C:
        _C[k] = {s: g for s, g in R[k].groupby('slug')} if R.get(k) is not None else {}
    return _C[k].get(slug)

def book_at(slug, q):
    """replayed (bids, asks) of token0 implied at receive moment q (ms)."""
    k = (q - T0) // HOUR
    sub = SUB(k, slug)
    if sub is None:
        return None
    m = info.loc[slug]
    t0b = int(m.token0).to_bytes(32, 'big'); t1b = int(m.token1).to_bytes(32, 'big')
    pcs = sub[sub['event_type'] == 'price_change']
    cnt = pcs['asset_id'].value_counts()
    stored = cnt.index[0] if len(cnt) else t0b
    mirror = stored == t1b
    snaps = sub[(sub['event_type'] == 'book') & (sub['asset_id'] == stored) & (sub['recv'] <= q)]
    if len(snaps):
        s = snaps.sort_values(['ts', 'row_ordinal']).iloc[-1]
        bids = {round(float(x['price']), 4): float(x['size']) for x in s['bids']}
        asks = {round(float(x['price']), 4): float(x['size']) for x in s['asks']}
        base = s['ts']
    else:
        o = OPEN.get(k)
        if o is None or stored not in o:
            return None
        bids, asks = dict(o[stored][0]), dict(o[stored][1])
        base = T0 + k * HOUR
    ch = pcs[(pcs['asset_id'] == stored) & (pcs['recv'] <= q) & (pcs['ts'] >= base)].sort_values(['ts', 'row_ordinal'])
    for p, sz, sd in zip(ch['price'], ch['size'], ch['side']):
        p = round(float(p), 4); sz = float(sz)
        bk = bids if sd == 'BUY' else asks
        if sz == 0:
            bk.pop(p, None)
        else:
            bk[p] = sz
    if mirror:
        bids, asks = {round(1 - p, 4): s for p, s in asks.items()}, {round(1 - p, 4): s for p, s in bids.items()}
    return bids, asks, stored

def bba_rec(slug, q, stored):
    k = (q - T0) // HOUR
    rows = SUB(k, slug)
    if rows is None:
        return None
    s = rows[(rows['event_type'] == 'best_bid_ask') & (rows['asset_id'] == stored) & (rows['recv'] <= q)]
    if not len(s):
        return None
    s = s.sort_values(['recv', 'ts', 'row_ordinal']).iloc[-1]
    return (round(float(s['best_bid']), 4) if s['best_bid'] is not None else 0.0, round(float(s['best_ask']), 4) if s['best_ask'] is not None and s['best_ask'] == s['best_ask'] else 1.0)

out = []
for slug, g in allr.groupby('slug'):
    if slug not in info.index:
        continue
    m = info.loc[slug]
    delay = int(round(float(m.delay_s) * 1000)); fee = float(m.fee_rate)
    pr = g[(g['event_type'] == 'last_trade_price') & (g['tokn'] >= 0)].sort_values(['recv', 'ts', 'row_ordinal'])
    if len(pr) < 6:
        continue
    t = pr['recv'].to_numpy(); p = np.round(np.array([float(x) for x in pr['price']]), 4); p = np.round(np.where(pr['tokn'].to_numpy() == 1, 1 - p, p), 4)
    alive_t = np.sort(g['recv'].to_numpy())
    res = g[g['event_type'] == 'market_resolved']
    res_t = res['recv'].min() if len(res) else None
    for D in D_LIST:
        Dm = D * 1000
        block = -10**18
        start_from = T0 - HOUR + 300_000 if R[-1] is not None else T0 + 300_000
        for i in range(len(t)):
            ti = t[i]
            if ti < start_from or ti >= T0 + HOUR or ti <= block:
                continue
            lo = bisect.bisect_left(t, ti - 300_000); hi = bisect.bisect_left(t, ti)
            pre = p[lo:hi]
            if len(pre) < 5 or pre.max() - pre.min() > 0.04 + 1e-9:
                continue
            L = float(np.median(pre))
            if not (0.05 - 1e-9 <= L <= 0.95 + 1e-9) or abs(p[i] - L) < 0.03 - 1e-9:
                continue
            whi = bisect.bisect_right(t, ti + Dm)
            w = p[i:whi]; dev = w - L
            if np.abs(dev).max() < 0.10 - 1e-9:
                continue
            block = ti + 600_000
            if ti < T0:
                continue
            j = int(np.argmax(np.abs(dev))); up = dev[j] > 0
            lim = float(w.max()) if up else 1 - float(w.min())
            q = ti + Dm + delay
            row = dict(slug=slug, event=m.event, fam=m.fam, in_sample=bool(m.in_sample), D=D, t0=ti, dir='up' if up else 'down',
                       L=L, lim=round(lim, 6), n_pre=len(pre), n_win=len(w), max_recv_used=int(t[whi - 1]))
            a = bisect.bisect_left(alive_t, q - 60_000)
            row['alive'] = a < len(alive_t) and alive_t[a] <= q
            row['resolved_at_q'] = res_t is not None and res_t <= q
            sh = cost = ef = 0.0; chk = None
            bk = book_at(slug, q) if row['alive'] and not row['resolved_at_q'] else None
            if bk is not None:
                bids, asks, stored = bk
                rec = bba_rec(slug, q, stored)
                rb = (max(bids) if bids else 0.0, min(asks) if asks else 1.0)
                if rec is not None:
                    if stored != int(m.token0).to_bytes(32, 'big'):
                        rb = (1 - rb[1], 1 - rb[0])
                    chk = abs(rec[0] - rb[0]) < 1e-9 and abs(rec[1] - rb[1]) < 1e-9
                lv = sorted(asks.items()) if up else sorted(((round(1 - bp, 4), s) for bp, s in bids.items()))
                rem = 50.0
                for px, s in lv:
                    if px > lim + 1e-9 or rem <= 1e-12:
                        break
                    n = min(s, rem / px); sh += n; cost += n * px; ef += fee * px * (1 - px) * n; rem -= n * px
            row.update(chk=chk, sh=sh, cost=cost, fee=ef)
            # exit
            vx = xf = un = 0.0
            if sh > 0:
                qx = ti + 600_000 + delay
                r0 = float(m.result0); rbought = r0 if up else 1 - r0
                if res_t is not None and res_t <= qx:
                    vx = sh * rbought
                else:
                    bx = book_at(slug, qx)
                    if bx is None:
                        vx = float('nan')
                    else:
                        bids, asks, _ = bx
                        lv = sorted(bids.items(), reverse=True) if up else sorted(((round(1 - ap, 4), s) for ap, s in asks.items()), reverse=True)
                        rem = sh
                        for px, s in lv:
                            if rem <= 1e-12:
                                break
                            n = min(s, rem); vx += n * px; xf += fee * px * (1 - px) * n; rem -= n
                        un = rem; vx += rem * rbought
            row.update(vexit=vx, xfee=xf, unabs=un, pnl=vx - xf - cost - ef)
            out.append(row)
pd.DataFrame(out).to_csv(OUT, index=False)
print(TAG, len(out))
