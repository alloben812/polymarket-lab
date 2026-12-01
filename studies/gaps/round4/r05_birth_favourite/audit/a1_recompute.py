# R4-05 audit: independent recomputation of rule F from the executor's extracted prints (tr), book snapshots (snap),
# archive resolutions (res), first-seen times (fs) and the gamma copies. Does not import any executor code.
# Run: python3 -I a1_recompute.py
import json, glob, os, sys
from datetime import datetime, timezone
import numpy as np, pandas as pd, pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '../../../../..'))
D = os.path.join(ROOT, 'data/round4_r05_birth_favourite')
H = os.path.join(D, 'hours_final')

def ms(s):
    if s is None or s == '' or (isinstance(s, float) and np.isnan(s)): return np.nan
    s = s.replace(' ', 'T').replace('Z', '+00:00')
    if s.endswith('+00'): s += ':00'
    return datetime.fromisoformat(s).timestamp() * 1000

W0 = ms('2026-11-25T02:00:00Z'); W1 = ms('2026-11-28T18:00:00Z'); REC_END = ms('2026-11-30T00:00:00Z')

# ---- gamma (own parse) ----
g = {}
for fn in ['gamma_births_r04.jsonl', 'gamma_esports.jsonl', 'gamma_refresh.jsonl']:
    with open(os.path.join(D, fn)) as f:
        for ln in f:
            r = json.loads(ln); g[r['cid']] = r   # refresh last: overrides
def gfield(cid):
    r = g.get(cid)
    if r is None: return None
    toks = json.loads(r['clobTokenIds']) if r.get('clobTokenIds') else []
    op = json.loads(r['outcomePrices']) if r.get('outcomePrices') else None
    win = None
    if r.get('closed') and op and len(op) == 2:
        f = [float(x) for x in op]
        if sorted(f) == [0.0, 1.0]: win = int(np.argmax(f))
    return dict(created=ms(r.get('createdAt')), end=ms(r.get('endDate')), closed_t=ms(r.get('closedTime')),
                win=win, toks=toks, ev=r.get('event_id') or ('m' + cid), slug=r.get('slug'), ev_slug=r.get('event_slug'))

# ---- market list: category and archive class (file name) from the executor's markets table (inputs only) ----
mk = pd.read_parquet(os.path.join(D, 'markets.parquet'), columns=['cid', 'cat', 'klass', 'nm_hour', 't_first', 'cls', 'birth', 'sched_h', 'ev_key'])
mk = mk.drop_duplicates('cid')

# ---- first record: own min over fs files ----
fs = pd.concat([pq.read_table(f).to_pandas() for f in sorted(glob.glob(H + '/*.fs.parquet'))])
fs_min = fs.groupby('cid').t_first.min()

rows = []
for r in mk.itertuples():
    gf = gfield(r.cid)
    if gf is None: continue
    rows.append(dict(cid=r.cid, cat=r.cat, klass=r.klass, created=gf['created'], end=gf['end'], closed_t=gf['closed_t'], win=gf['win'],
                     tok0=gf['toks'][0] if gf['toks'] else None, tok1=gf['toks'][1] if len(gf['toks']) > 1 else None,
                     ev=gf['ev'], slug=gf['slug'], ev_slug=gf['ev_slug'], tf_exec=r.t_first, tf_own=fs_min.get(r.cid, np.nan),
                     cls_exec=r.cls, birth_exec=r.birth, sched_exec=r.sched_h))
M = pd.DataFrame(rows).set_index('cid')
M['tf'] = M.tf_own.where(M.tf_own.notna(), M.tf_exec)
M['tf_diff'] = (M.tf_own - M.tf_exec).abs()
M['birth'] = (M.created >= W0) & (M.created < W1) & ((M.tf - M.created) >= -300e3) & ((M.tf - M.created) <= 3600e3) & M.klass.isin(['other', 'esports'])
M['sched_h'] = (M.end - M.created) / 3.6e6
# class L/S: event has >= 3 candidate markets of class other with a gamma record created in the same UTC clock hour
oth = M[M.klass == 'other'].copy(); oth['hr'] = (oth.created // 3.6e6)
cnt = oth.groupby(['ev', 'hr']).size()
M['hr'] = M.created // 3.6e6
M['grp'] = [cnt.get((e, h), 0) for e, h in zip(M.ev, M.hr)]
M['cls'] = np.where(M.grp >= 3, 'L', 'S')
SPORT_CATS = {'sports', 'sports.cfb', 'sports.nba', 'esports'}
M['deciding_mkt'] = M.birth & (M.klass == 'other') & ~M.cat.isin(SPORT_CATS) & ~(M.sched_h < 25)

# ---- resolutions ----
res = pd.concat([pq.read_table(f).to_pandas() for f in sorted(glob.glob(H + '/*.res.parquet'))]).sort_values('t').drop_duplicates('cid')
res = res.set_index('cid')

def dec(h):
    return str(int(h, 16)) if h and not h.isdigit() else h

# ---- prints and triggers (own) ----
tr = pd.concat([pq.read_table(f, columns=['cid', 'asset', 'canon', 't', 'price', 'size', 'buy', 'pbb', 'pbk']).to_pandas() for f in sorted(glob.glob(H + '/*.tr.parquet'))])
tr = tr[tr.cid.isin(M.index[M.birth])].drop_duplicates(['cid', 'asset', 't', 'price', 'size', 'buy'])
tr['created'] = M.created.reindex(tr.cid).values
tr['age'] = tr.t - tr.created
inband = tr[(tr.buy == 1) & (tr.age >= 0) & (tr.age < 6 * 3.6e6) & (tr.price >= 0.70 - 1e-9) & (tr.price <= 0.90 + 1e-9)]
trig = inband.sort_values(['cid', 't']).groupby('cid').head(1).set_index('cid')
# first buy of token flag
fb = tr[(tr.buy == 1) & (tr.age >= 0)].sort_values('t').groupby(['cid', 'asset']).head(1)
fbk = set(zip(fb.cid, fb.asset, fb.t))
trig['first_buy'] = [(c, a, t) in fbk for c, a, t in zip(trig.index, trig.asset, trig.t)]

# ---- snapshots ----
sn = pd.concat([pq.read_table(f).to_pandas() for f in sorted(glob.glob(H + '/*.snap.parquet'))])
sn = sn[sn.kind == 'F']

RATE = {'weather': 0.01, 'crypto': 0.01, 'crypto.bitcoin': 0.01, 'finance': 0.05, 'tech': 0.05, 'elections': 0.05, 'geopolitics': 0.0,
        'economy': 0.01, 'pop-culture': 0.01, 'esports': 0.05}
def rate(cat): return RATE.get(cat, 0.05)

def side_levels(s, want_asks, is_canon):
    # returns list of (price, size) of the trade token, asks ascending / bids descending
    if is_canon:
        p, q = (s.ask_p, s.ask_s) if want_asks else (s.bid_p, s.bid_s)
        lv = [(round(float(a), 4), float(b)) for a, b in zip(p, q)]
    else:
        p, q = (s.bid_p, s.bid_s) if want_asks else (s.ask_p, s.ask_s)
        lv = [(round(1 - float(a), 4), float(b)) for a, b in zip(p, q)]
    lv = [x for x in lv if x[1] > 0]
    lv.sort(key=lambda x: x[0], reverse=not want_asks)
    return lv

def buy(lv, budget, cap, fr):
    sh = no = fee = 0.0
    for p, q in lv:
        if p > cap + 1e-12: break
        rem = budget - no
        if rem <= 1e-12: break
        k = min(q, rem / p); sh += k; no += k * p; fee += fr * k * p * (1 - p)
    return sh, no, fee

def sell(lv, shares, fr):
    left = shares; pro = fee = 0.0
    for p, q in lv:
        if left <= 1e-12: break
        k = min(q, left); left -= k; pro += k * p; fee += fr * k * p * (1 - p)
    return shares - left, pro, fee, left

def adjmid(s, is_canon):
    a = [x for x in side_levels(s, True, is_canon) if x[1] >= 5]; b = [x for x in side_levels(s, False, is_canon) if x[1] >= 5]
    if not a or not b: return np.nan
    return (a[0][0] + b[0][0]) / 2

snidx = {(r.cid, r.delay_ms, r.phase): r for r in sn.itertuples()}
out = []; issues = []
for cid, t in trig.iterrows():
    m = M.loc[cid]
    tokdec = dec(t.asset)
    if tokdec == m.tok0: ti = 0
    elif tokdec == m.tok1: ti = 1
    else: ti = -1; issues.append(('token_unmatched', cid))
    e = snidx.get((cid, 60000, 0))
    rec = dict(cid=cid, trig_t=t.t, price=t.price, age_h=t.age / 3.6e6, ti=ti, first_buy=t.first_buy, cls=m.cls, cat=m['cat'], ev=m.ev,
               ev_slug=m.ev_slug, slug=m.slug, created=m.created, deciding_mkt=m.deciding_mkt, sched_h=m.sched_h)
    # side consistency on pre-print book of canonical token
    is_canon = (t.asset == e.canon) if e is not None else (t.canon is None or t.asset == t.canon)
    bk = t.pbk if is_canon else (1 - t.pbb if not np.isnan(t.pbb) else np.nan)
    rec['consistent'] = (t.price >= bk - 0.0005) if not np.isnan(bk) else np.nan
    if e is None: rec['status'] = 'no_entry_snap'; out.append(rec); continue
    rec['entry_due_ok'] = (e.due == t.t + 60000) and (e.last_upd <= e.due)
    fr = rate(m['cat'])
    lv = side_levels(e, True, is_canon)
    sh, no, fee = buy(lv, 20.0, 0.90, fr)
    rec['max_fill_px'] = max([p for p, q in lv if p <= 0.90 + 1e-12], default=np.nan)
    if sh <= 0: rec['status'] = 'no_entry'; out.append(rec); continue
    rec.update(status='entry', shares=sh, notional=no, fee_in=fee, cost=no + fee)
    X = t.t + 60000 + 24 * 3.6e6
    # resolution
    rt = np.nan; wtok = None
    if cid in res.index:
        rt = res.loc[cid, 't']; wtok = dec(res.loc[cid, 'winner'])
        wi = 0 if wtok == m.tok0 else (1 if wtok == m.tok1 else None)
    elif m.win is not None and not (isinstance(m.win, float) and np.isnan(m.win)):
        rt = m.closed_t; wi = int(m.win)
    else:
        wi = None
    rec['res_t'] = rt; rec['win_idx'] = wi
    outv = (1.0 if wi == ti else 0.0) if wi is not None else np.nan
    rec['out_val'] = sh * outv if not np.isnan(outv) else np.nan
    x = snidx.get((cid, 60000, 1))
    if not np.isnan(rt) and rt <= X:
        rec.update(exit_src='settled', net=sh * outv, bid_sh=0.0, rem=0.0, fee_out=0.0, mid_val=sh * outv)
    elif x is None:
        rec.update(exit_src='no_exit_snap', net=np.nan)
    else:
        rec['exit_due_ok'] = (x.due == X)
        bl = side_levels(x, False, is_canon)
        sold, pro, fo, left = sell(bl, sh, fr)
        remv = 0.0
        if left > 1e-12 and not np.isnan(rt) and rt <= REC_END and not np.isnan(outv): remv = left * outv
        rec.update(exit_src='bids', bid_sh=sold, rem=left, fee_out=fo, net=pro - fo + remv, proceeds=pro)
        am = adjmid(x, is_canon); rec['mid_val'] = sh * am if not np.isnan(am) else np.nan
    out.append(rec)

E = pd.DataFrame(out)
E.to_parquet(os.path.join(HERE, 'a1_entries.parquet'))
dec_ = E[E.deciding_mkt & (E.status == 'entry') & E.net.notna()].copy()
dec_['res'] = dec_.net - dec_.cost
N = len(dec_); nev = dec_.ev.nunique(); cost = dec_.cost.sum()
RET = dec_.res.sum() / cost
# bootstrap over events
evs = dec_.groupby('ev').agg(r=('res', 'sum'), c=('cost', 'sum'))
rng = np.random.default_rng(20261201)
idx = rng.integers(0, len(evs), size=(2000, len(evs)))
rv = evs.r.values[idx].sum(1) / evs.c.values[idx].sum(1)
p5, p95 = np.percentile(rv, [5, 95])
pos = dec_[dec_.res > 0]
ev_share = pos.groupby('ev').res.sum().sort_values(ascending=False) / pos.res.sum()
dec_['day'] = pd.to_datetime(dec_.created, unit='ms', utc=True).dt.strftime('%Y-%m-%d')
day_share = pos.assign(day=dec_.loc[pos.index, 'day']).groupby('day').res.sum().sort_values(ascending=False) / pos.res.sum()
bids_share = (dec_.notional * dec_.bid_sh / dec_.shares).sum() / dec_.notional.sum()
midc = dec_[dec_.mid_val.notna()]; outc = dec_[dec_.out_val.notna()]
srt = dec_.sort_values('created'); half = len(srt) // 2 + len(srt) % 2
h1, h2 = srt.iloc[:half], srt.iloc[half:]
res_ = dict(
    births_deciding=int(M.deciding_mkt.sum()), births_LS=int((M.birth & (M.klass == 'other')).sum()),
    triggers_all_births=int(len(trig)), triggers_deciding=int(E.deciding_mkt.sum()),
    entries_deciding=N, no_entry_deciding=int((E.deciding_mkt & (E.status == 'no_entry')).sum()),
    no_snap=int((E.status == 'no_entry_snap').sum()), events=nev, days=int(dec_.day.nunique()),
    notional=dec_.notional.sum(), cost=cost, fee_in=dec_.fee_in.sum(), fee_out=dec_.fee_out.sum(),
    RET=RET, p5=p5, p95=p95, RET_nofee=(dec_.net + dec_.fee_out - dec_.notional).sum() / dec_.notional.sum(),
    RET_mid=(midc.mid_val - midc.cost).sum() / midc.cost.sum(), mid_cov=midc.cost.sum() / cost,
    RET_out=(outc.out_val - outc.cost).sum() / outc.cost.sum(), out_cov=outc.cost.sum() / cost, n_no_out=int(dec_.out_val.isna().sum()),
    top_event_share=ev_share.iloc[0], top_event=ev_share.index[0], top3_event=ev_share.iloc[:3].sum(), top10_event=ev_share.iloc[:10].sum(),
    top_day_share=day_share.iloc[0], top_day=day_share.index[0], top3_day=day_share.iloc[:3].sum(),
    bids_share=bids_share, n_settled=int((dec_.exit_src == 'settled').sum()), usd_settled=dec_[dec_.exit_src == 'settled'].notional.sum(),
    n_remainder=int((dec_.rem > 1e-9).sum()),
    half1=h1.res.sum() / h1.cost.sum(), half2=h2.res.sum() / h2.cost.sum(),
    max_entry_level_px=float(E.max_fill_px.max()), entry_due_all_ok=bool(E[E.status == 'entry'].entry_due_ok.all()),
    exit_due_all_ok=bool(dec_[dec_.exit_src == 'bids'].exit_due_ok.all()),
    min_created_deciding=str(pd.to_datetime(dec_.created.min(), unit='ms', utc=True)), max_created_deciding=str(pd.to_datetime(dec_.created.max(), unit='ms', utc=True)),
    one_per_market=bool(dec_.cid.is_unique), first_buy_share=float(E[E.deciding_mkt].first_buy.mean()),
    consistent_share=float(E[E.deciding_mkt].consistent.dropna().astype(float).mean()),
    tf_diff_gt1s=int((M.tf_diff > 1000).sum()), issues=len(issues),
    deciding_cats=sorted(dec_.cat.unique().tolist()), min_sched_h=float(dec_.sched_h.min()), n_sched_nan=int(dec_.sched_h.isna().sum()),
)
fam = dec_.assign(fam=dec_.ev_slug.fillna(dec_.slug).str.replace(r'[0-9]+', '', regex=True))
res_['n_families_raw'] = int(fam.fam.nunique())
print(json.dumps({k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in res_.items()}, indent=1, default=str))
json.dump(res_, open(os.path.join(HERE, 'a1_numbers.json'), 'w'), indent=1, default=str)
# birth/class comparisons with the executor's market table
cmp = M[M.birth & (M.klass == 'other')]
print('birth mismatch own vs exec:', int((M.birth != M.birth_exec.astype(bool)).sum()))
print('cls mismatch among own births (L/S/short_life exec):', cmp.cls_exec.value_counts().to_dict())
print('deciding-market mismatch:', int((M.deciding_mkt != (M.birth_exec.astype(bool) & M.cls_exec.isin(['L', 'S']))).sum()))
x = M[M.deciding_mkt]; print('own cls vs exec cls on deciding:', pd.crosstab(x.cls, x.cls_exec).to_dict())
