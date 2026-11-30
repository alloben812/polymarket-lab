"""Auditor's Binance BTCUSDT 1 s klines (lead 1 audit): download the public daily dumps again and store closes as npz.
usage: python3 -I abin.py <raw_dir> <out_npz> <day> [<day> ...]   (days YYYY-MM-DD, UTC)
UA research-probe/1.0. The zip is deleted after reading. npz: t (int64 open second), c (close)."""
import sys, os, io, zipfile, urllib.request, time
import numpy as np

raw, out = sys.argv[1:3]
days = sys.argv[3:]
os.makedirs(raw, exist_ok=True)
T, C = [], []
for d in days:
    url = f"https://data.binance.vision/data/spot/daily/klines/BTCUSDT/1s/BTCUSDT-1s-{d}.zip"
    blob = None
    for a in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "research-probe/1.0"}), timeout=120) as r:
                blob = r.read()
            break
        except Exception as e:  # noqa
            print("retry", d, e, flush=True); time.sleep(5)
    if not blob:
        print("missing", d, flush=True); continue
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        txt = z.read(z.namelist()[0]).decode()
    rows = [ln.split(",") for ln in txt.splitlines() if ln and ln[0].isdigit()]
    t = np.array([int(r[0]) for r in rows], dtype=np.int64)
    t = np.where(t > 10**14, t // 10**6, t // 10**3)
    c = np.array([float(r[4]) for r in rows])
    T.append(t); C.append(c)
    print(d, len(t), flush=True)
t = np.concatenate(T); c = np.concatenate(C); o = np.argsort(t)
np.savez(out, t=t[o], c=c[o])
