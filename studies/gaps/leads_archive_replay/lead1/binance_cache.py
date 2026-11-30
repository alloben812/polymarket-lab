"""Concatenate the cached Binance BTCUSDT 1s daily dumps (2026-08-17..2026-11-30, whatever exists) into one npz.
usage: python3 -I binance_cache.py <out_npz>
Uses pmlab.px._read_zip (the toolkit reader) on the files in data/binance_1s; no network."""
import sys, datetime as dt
sys.path.insert(0, "/home/user/polymarket-lab")
import numpy as np
from pmlab import px
ts, ps, days = [], [], []
d = dt.date(2026, 8, 17)
while d <= dt.date(2026, 11, 30):
    p = px.STORE / f"BTCUSDT-1s-{d.isoformat()}.zip"
    if p.exists():
        t, c = px._read_zip(p); ts.append(t); ps.append(c); days.append(d.isoformat())
    d += dt.timedelta(days=1)
t = np.concatenate(ts); c = np.concatenate(ps)
np.savez(sys.argv[1], t=t, p=c, days=np.array(days))
print(len(days), days[0], days[-1], len(t))
