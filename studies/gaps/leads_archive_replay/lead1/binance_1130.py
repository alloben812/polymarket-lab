"""BTCUSDT 1s closes for 2026-11-30 (no daily dump yet) from the public mirror data-api.binance.vision, UA
research-probe/1.0, 2 requests a second at most. usage: python3 -I binance_1130.py <out_npz>"""
import json, sys, time, urllib.request
import numpy as np
d0 = 1796083200 - 86400  # 2026-11-30 00:00 UTC
end = min(d0 + 86400, int(time.time()) - 5)
ts, ps = [], []
cur = d0
while cur < end:
    url = f"https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1s&startTime={cur*1000}&limit=1000"
    req = urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        rows = json.loads(r.read())
    if not rows:
        break
    for x in rows:
        ts.append(int(x[0]) // 1000); ps.append(float(x[4]))
    nxt = int(rows[-1][0]) // 1000 + 1
    if nxt <= cur:
        break
    cur = nxt
    time.sleep(0.5)
np.savez(sys.argv[1], t=np.array(ts, np.int64), p=np.array(ps))
print(len(ts), ts[0], ts[-1])
