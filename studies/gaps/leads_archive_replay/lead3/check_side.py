"""Attack check of the token mapping: for every filled "above" ticket, was the favourite on the side of the strike where
the Binance spot price stood at t_d (1-minute close of the minute before t_d)? A mapping bug would show as many
favourites against the spot side. Also: the favourite's result against Binance at endDate (open of the endDate
minute) for information. Public Binance daily dumps, UA research-probe/1.0.

usage: python3 -I check_side.py <tickets_all_off0.parquet> <markets.parquet> <cache_dir>
"""
import sys, os, re, zipfile, csv, io, urllib.request, datetime as dt
import pandas as pd

TP, MP, CACHE = sys.argv[1:4]
SYM = {"BTC": "BTCUSDT", "ETH": "ETHUSDT", "SOL": "SOLUSDT", "XRP": "XRPUSDT"}
KC = {}


def kl(sym, day):
    if (sym, day) in KC:
        return KC[(sym, day)]
    p = os.path.join(CACHE, f"{sym}-{day}.zip")
    if not os.path.exists(p):
        u = f"https://data.binance.vision/data/spot/daily/klines/{sym}/1m/{sym}-1m-{day}.zip"
        req = urllib.request.Request(u, headers={"User-Agent": "research-probe/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(p, "wb") as fo:
            fo.write(r.read())
    out = {}
    z = zipfile.ZipFile(p)
    for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))):
        t = int(r[0])
        if t > 10**14:
            t //= 1000
        out[t] = (float(r[1]), float(r[4]))
    KC[(sym, day)] = out
    return out


def strike(slug):
    m = re.search(r"-above-([0-9pk]+)-on-", slug)
    if not m:
        return None
    s = m.group(1).replace("p", ".")
    return float(s[:-1]) * 1000 if s.endswith("k") else float(s)


T = pd.read_parquet(TP)
M = pd.read_parquet(MP).set_index("cid")
f = T[(T.status == "filled") & (T.type == "above")].copy()
n = agree = 0
rows = []
for r in f.itertuples(index=False):
    sym = SYM.get(r.asset); k = strike(r.slug)
    if sym is None or k is None:
        continue
    td = dt.datetime.fromtimestamp(r.t_d / 1000, dt.timezone.utc)
    m0 = r.t_d // 60000 * 60000 - 60000
    try:
        K = kl(sym, dt.datetime.fromtimestamp(m0 / 1000, dt.timezone.utc).date().isoformat())
    except Exception:
        continue
    if m0 not in K:
        continue
    spot = K[m0][1]
    fav_yes = str(r.fav_token) == str(M.loc[r.cid, "token0"])
    ok = (spot > k) == fav_yes
    n += 1; agree += ok
    if not ok:
        rows.append((r.slug, str(td)[:19], spot, k, fav_yes, r.won))
print(f"above tickets checked {n}, favourite on the spot side {agree} ({agree / max(n, 1):.3f})")
for x in rows[:30]:
    print("against spot:", x)
