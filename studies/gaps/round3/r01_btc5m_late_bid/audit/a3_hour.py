"""Auditor's own replay of one archive hour (hash-fixed sample) for the 12 BTC 5m windows:
side check, liveness and status at T=(a),(b),(c), replay match, queue Q at 0.990, and fills of placed orders.
No executor code. Usage: a3_hour.py <crypto.parquet> <opening_state.parquet> <tag> <out.json>"""
import sys, json, datetime as dt, collections, math
import pyarrow.parquet as pq, pyarrow as pa, pyarrow.compute as pc
import numpy as np
sys.path.insert(0, '/home/user/polymarket-lab/studies/gaps/round3/r01_btc5m_late_bid/audit')
from a1_leader import leader

crypto, opening, tag, outp = sys.argv[1:5]
h = int(dt.datetime.strptime(tag, '%Y-%m-%dT%H').replace(tzinfo=dt.timezone.utc).timestamp())
mk = {}
for l in open('/home/user/polymarket-lab/data/leads_archive_replay/lead1/markets.jsonl'):
    r = json.loads(l)
    if not r.get('slug'): continue
    t0 = int(r['slug'].rsplit('-', 1)[1])
    if h <= t0 < h + 3600: mk[t0] = r
assert len(mk) == 12, len(mk)
cid2t0 = {bytes.fromhex(r['cid'][2:]): t0 for t0, r in mk.items()}
up_tok = {t0: int(r['tokens'][r['outcomes'].index('Up')]).to_bytes(32, 'big') for t0, r in mk.items()}
dn_tok = {t0: int(r['tokens'][r['outcomes'].index('Down')]).to_bytes(32, 'big') for t0, r in mk.items()}

cols = ['event_type', 'timestamp', 'market', 'asset_id', 'bids', 'asks', 'price', 'size', 'side', 'best_bid', 'best_ask',
        'recv_lag_ms', 'row_ordinal', 'new_tick_size']
pf = pq.ParquetFile(crypto)
keys = pa.array(list(cid2t0.keys()), pa.binary())
parts = []
for i in range(pf.num_row_groups):
    t = pf.read_row_group(i, columns=cols)
    m = t.column('market').cast(pa.binary()) if pa.types.is_dictionary(t.schema.field('market').type) else t.column('market')
    t = t.filter(pc.is_in(pc.cast(t.column('market'), pa.binary()), value_set=keys))
    if t.num_rows: parts.append(t)
T = pa.concat_tables(parts)
df = T.to_pandas()
del T, parts
bz = lambda x: bytes(x) if isinstance(x, (bytes, bytearray)) else b''
df['market'] = df['market'].astype(object).map(bz); df['asset_id'] = df['asset_id'].astype(object).map(bz)
# robust ms conversion
df['ts'] = (df['timestamp'] - dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)).dt.total_seconds().mul(1000).round().astype('int64')
df['recv'] = df['ts'] + df['recv_lag_ms']
df['t0'] = df['market'].map(cid2t0)
print('rows', len(df), df['event_type'].value_counts().to_dict())

os_t = pq.read_table(opening, columns=['market', 'asset_id', 'bids', 'asks', 'book_as_of', 'best_bid', 'best_ask'])
os_t = os_t.filter(pc.is_in(os_t.column('market'), value_set=keys)).to_pandas()
os_t['market'] = os_t['market'].map(bytes); os_t['asset_id'] = os_t['asset_id'].map(bytes)

f = lambda x: None if x is None else float(x)
out = {'tag': tag, 'windows': [], 'side': collections.Counter(), 'orders': []}
for t0 in sorted(mk):
    t1 = t0 + 300
    d = df[df.t0 == t0]
    book_assets = d[d.event_type.isin(['book', 'price_change'])]['asset_id'].value_counts()
    stored = book_assets.index[0] if len(book_assets) else None
    st_lab = 'Up' if stored == up_tok[t0] else ('Down' if stored == dn_tok[t0] else None)
    w = {'t0': t0, 'stored': st_lab, 'assets_with_book_rows': len(book_assets)}
    tr_other = d[(d.event_type == 'last_trade_price') & (d.asset_id != stored)]
    d = d[(d.asset_id == stored) | (d.event_type.isin(['market_resolved', 'tick_size_change', 'new_market']))].copy()
    prio = {'book': 1, 'price_change': 1, 'tick_size_change': 1, 'best_bid_ask': 2, 'market_resolved': 2, 'new_market': 2, 'last_trade_price': 0}
    d['prio'] = d.event_type.map(prio)
    d = d.sort_values(['recv', 'prio', 'ts', 'row_ordinal'], kind='stable')
    bids, asks = {}, {}; lts_b, lts_a = {}, {}
    o = os_t[(os_t.market == bytes.fromhex(mk[t0]['cid'][2:])) & (os_t.asset_id == stored)]
    if len(o):
        r0 = o.iloc[0]; S0 = -1
        for lv in (r0['bids'] if r0['bids'] is not None else []): bids[float(lv['price'])] = float(lv['size'])
        for lv in (r0['asks'] if r0['asks'] is not None else []): asks[float(lv['price'])] = float(lv['size'])
    w['opening_state'] = bool(len(o))
    def bb(): return max((p for p, s in bids.items() if s > 0), default=None)
    def ba(): return min((p for p, s in asks.items() if s > 0), default=None)
    Ts = {'a': (t1 - 30) * 1000, 'b': (t1 - 10) * 1000, 'c': (t1 + 2) * 1000}
    snaps = {}; last_bba = None; resolved_recv = None; tick001 = None
    pending = sorted(Ts.items(), key=lambda x: x[1]); pi = 0
    rows = list(d[['event_type', 'ts', 'recv', 'row_ordinal', 'bids', 'asks', 'price', 'size', 'side', 'best_bid', 'best_ask', 'new_tick_size']].itertuples(index=False))
    trades = []; bookrows = []
    def snapshot(lab):
        snaps[lab] = {'bb': bb(), 'ba': ba(), 'bids': dict(bids), 'asks': dict(asks), 'last_bba': last_bba, 'resolved': resolved_recv, 'tick001': tick001}
    for r in rows:
        while pi < len(pending) and r.recv > pending[pi][1]:
            snapshot(pending[pi][0]); pi += 1
        et = r.event_type
        if et == 'book':
            S = r.ts
            nb = {float(l['price']): float(l['size']) for l in (r.bids if r.bids is not None else [])}
            na = {float(l['price']): float(l['size']) for l in (r.asks if r.asks is not None else [])}
            for side, new, lts in ((bids, nb, lts_b), (asks, na, lts_a)):
                for p in list(side):
                    if lts.get(p, -1) <= S and p not in new: del side[p]
                for p, s in new.items():
                    if lts.get(p, -1) <= S: side[p] = s; lts[p] = S
            bookrows.append(r.recv)
        elif et == 'price_change':
            p = float(r.price); s = float(r.size)
            side, lts = (bids, lts_b) if r.side == 'BUY' else (asks, lts_a)
            if r.ts >= lts.get(p, -1):
                side[p] = s; lts[p] = r.ts
            bookrows.append(r.recv)
            if tick001 is None and abs(round(p * 100) - p * 100) > 1e-6: tick001 = r.recv
        elif et == 'best_bid_ask':
            last_bba = (f(r.best_bid), f(r.best_ask))
        elif et == 'market_resolved':
            resolved_recv = r.recv if resolved_recv is None else resolved_recv
        elif et == 'tick_size_change':
            if r.new_tick_size is not None and abs(float(r.new_tick_size) - 0.001) < 1e-9 and tick001 is None: tick001 = r.recv
        elif et == 'last_trade_price':
            p = float(r.price); sz = float(r.size)
            b, a = bb(), ba()
            trades.append((r.recv, r.ts, r.row_ordinal, p, sz, r.side))
            if tick001 is None and abs(round(p * 100) - p * 100) > 1e-6: tick001 = r.recv
            if r.side == 'BUY':
                if a is None: out['side']['BUY_empty'] += 1
                else: out['side']['BUY_n'] += 1; out['side']['BUY_exact'] += abs(p - a) < 1e-6
            elif r.side == 'SELL':
                if b is None: out['side']['SELL_empty'] += 1
                else: out['side']['SELL_n'] += 1; out['side']['SELL_exact'] += abs(p - b) < 1e-6
    while pi < len(pending): snapshot(pending[pi][0]); pi += 1
    res_recv_all = resolved_recv
    w['resolved_recv_minus_t1_s'] = None if resolved_recv is None else resolved_recv / 1000 - t1
    bookrows = np.array(bookrows); tr_recv = np.array([x[0] for x in trades])
    w['T'] = {}
    for lab, Tm in Ts.items():
        sn = snaps[lab]
        live_book = bool(((bookrows >= Tm - 10000) & (bookrows <= Tm)).any()) if len(bookrows) else False
        live_tr = bool(((tr_recv >= Tm - 60000) & (tr_recv <= Tm)).any()) if len(tr_recv) else False
        res_by_T = sn['resolved'] is not None and sn['resolved'] <= Tm
        L, G, z = leader(t0, Tm / 1000.0)
        if st_lab is None: stat = '1_no_rows'
        elif res_by_T: stat = '2_resolved'
        elif not (live_book and live_tr): stat = '3_not_live'
        elif L not in ('Up', 'Down'): stat = '4_close_call'
        else: stat = 'pass_1_4'
        bbs, bas = sn['bb'], sn['ba']
        m = None
        if sn['last_bba'] is not None:
            lb, la = sn['last_bba']
            norm = lambda x: None if x is None or x <= 0 or x >= 1 else round(x, 4)
            m = (norm(bbs) == norm(lb)) and (norm(bas) == norm(la))
        rec = {'stat': stat, 'lead': L, 'live_book': live_book, 'live_tr': live_tr, 'bb': bbs, 'ba': bas, 'bba_row': sn['last_bba'], 'match': m,
               'tick001_by_T': sn['tick001'] is not None and sn['tick001'] <= Tm}
        # orders at 0.990 (and other prices) for passing windows: Q, fills per protocol queue rule
        if stat == 'pass_1_4' and st_lab == 'Up':
            rec['orders'] = {}
            for p in (0.990, 0.991, 0.995, 0.999):
                if p != 0.990 and not rec['tick001_by_T']: rec['orders'][p] = 'tick_not_proven'; continue
                if L == 'Up':
                    level = round(p, 3); Q = sn['bids'].get(level, 0.0); cross = bas is not None and bas <= p + 1e-9
                    hit = lambda pr, sd: sd == 'SELL' and pr <= level + 1e-9
                    through = lambda pr: pr < level - 1e-9
                else:
                    level = round(1 - p, 3); Q = sn['asks'].get(level, 0.0); cross = bbs is not None and bbs >= level - 1e-9
                    hit = lambda pr, sd: sd == 'BUY' and pr >= level - 1e-9
                    through = lambda pr: pr > level + 1e-9
                if cross: rec['orders'][p] = 'cross'; continue
                fills = {}
                for usd in (50, 200):
                    sh = math.floor(100 * usd / p) / 100
                    q = Q; filled = 0.0; first = None
                    # resolved time: earliest market_resolved recv in the whole hour
                    endt = res_recv_all if res_recv_all is not None and res_recv_all > Tm else (t1 + 120) * 1000
                    for (rv, ts_, ro, pr, sz, sd) in trades:
                        if rv <= Tm: continue
                        if rv > endt or filled >= sh - 1e-9: break
                        if not hit(pr, sd): continue
                        if through(pr): q = 0.0; rem = sz
                        else:
                            take = min(q, sz); q -= take; rem = sz - take
                        if rem > 0:
                            fnow = min(rem, sh - filled)
                            if fnow > 0 and first is None: first = (rv - Tm) / 1000
                            filled += fnow
                    fills[usd] = {'shares': sh, 'filled': round(filled, 6), 'first_s': first}
                rec['orders'][p] = {'side': L, 'level': level, 'Q': Q, 'fills': fills}
        w['T'][lab] = rec
    out['windows'].append(w)
out['side'] = dict(out['side'])
json.dump(out, open(outp, 'w'), default=str, indent=0)
s = out['side']; n = s.get('BUY_n', 0) + s.get('SELL_n', 0); e = s.get('BUY_exact', 0) + s.get('SELL_exact', 0)
print('side', s, e, n, e / max(n, 1))
for w in out['windows']:
    print(w['t0'], w['stored'], w['opening_state'], {k: (v['stat'], v['lead'], v['match'], {p: (o if isinstance(o, str) else (o['Q'], o['fills'][200]['filled'])) for p, o in v.get('orders', {}).items()}) for k, v in w['T'].items()})
