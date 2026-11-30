"""For each losing ticket: Binance 1-minute closes of the asset at t_d, at endDate - 1 min and endDate, plus the high and
low between t_d and endDate (public daily dumps on data.binance.vision, UA research-probe/1.0). Information only.

usage: python3 -I losers_underlying.py <summary.json> <cache_dir>
"""
import sys, os, json, zipfile, csv, io, urllib.request, datetime as dt

SUM, CACHE = sys.argv[1:3]
os.makedirs(CACHE, exist_ok=True)
SYM = {"BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT", "XRP": "XRPUSDT", "DOGE": "DOGEUSDT", "BNB": "BNBUSDT"}


def kl(sym, day):
    p = os.path.join(CACHE, f"{sym}-{day}.zip")
    if not os.path.exists(p):
        u = f"https://data.binance.vision/data/spot/daily/klines/{sym}/1m/{sym}-1m-{day}.zip"
        req = urllib.request.Request(u, headers={"User-Agent": "research-probe/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(p, "wb") as fo:
            fo.write(r.read())
    z = zipfile.ZipFile(p)
    out = {}
    for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))):
        t = int(r[0])
        if t > 10**14:
            t //= 1000
        out[t] = (float(r[1]), float(r[2]), float(r[3]), float(r[4]))
    return out


S = json.load(open(SUM))
for L in S["losers"]:
    sym = SYM.get(L["asset"])
    td = dt.datetime.fromisoformat(L["t_d_utc"])
    end = dt.datetime.fromtimestamp(L["end_ms"] / 1000, dt.timezone.utc)
    if sym is None:
        print(L["slug"], "no Binance symbol"); continue
    K = {}
    for d in {td.date(), end.date()}:
        try:
            K.update(kl(sym, d.isoformat()))
        except Exception as e:
            print("fetch failed", sym, d, type(e).__name__)
    m0 = int(td.timestamp()) // 60 * 60000
    me = int(end.timestamp()) * 1000
    seg = [K[t] for t in sorted(K) if m0 <= t < me]
    c_td = K.get(m0, (None,) * 4)[3]
    c_end1 = K.get(me - 60000, (None,) * 4)[3]
    c_end = K.get(me, (None,) * 4)[0]
    hi = max(x[1] for x in seg) if seg else None
    lo = min(x[2] for x in seg) if seg else None
    print(f"{L['slug']} | t_d {L['t_d_utc'][:19]} | close at t_d {c_td} | last 1m close before end {c_end1} | "
          f"open at end {c_end} | high {hi} low {lo} | move {None if not (c_td and c_end1) else round((c_end1 / c_td - 1) * 100, 2)}%")
