import csv, math, re, datetime as dt
import numpy as np
import sys
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/round2/r01_era5_gistemp")
import common as C
RAW = C.DATA + "/raw"

def ym(s):
    return (int(s[:4]), int(s[5:7]))

def load_era5():
    d = {}
    for l in open(RAW + "/era5_monthly_global.csv"):
        if l.startswith("#") or not l.strip() or l.startswith("date"): continue
        p = l.strip().split(",")
        d[ym(p[0])] = dict(t2m=float(p[1]), clim=float(p[2]), anom=float(p[3]))
    return d

def load_volgat():
    d = {}
    for l in open(RAW + "/volgat_gistemp_monthly.csv"):
        if l.startswith("date"): continue
        p = l.strip().split(",")
        d[ym(p[0])] = float(p[1])
    return d

def load_datasets():
    d = {}
    for l in open(RAW + "/gh_datasets_monthly.csv"):
        p = l.strip().split(",")
        if p[0] == "GISTEMP":
            d[ym(p[1])] = float(p[2])
    return d

def prev_months(y, m, n):
    out = []
    for _ in range(n):
        m -= 1
        if m == 0: y, m = y - 1, 12
        out.append((y, m))
    return out[::-1]

def fit(era, giss, y, m, n=120):
    ms = prev_months(y, m, n)
    X = np.array([era[k]["anom"] for k in ms]); Y = np.array([giss[k] for k in ms])
    b, a = np.polyfit(X, Y, 1)
    res = Y - (a + b * X)
    s = math.sqrt((res ** 2).sum() / (n - 2))
    return a, b, s

def Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))

def parse_bucket(title, question=""):
    """-> (lo, hi) in hundredths, integers; None for open ends. '<a' -> hi=a-1; '>b' -> lo=b+1."""
    t = (title or "").replace("ºC", "").replace("°C", "").replace("C", "").strip()
    m = re.match(r"^<\s*(-?\d+\.\d+)$", t)
    if m: return (None, round(float(m.group(1)) * 100) - 1)
    m = re.match(r"^>\s*(-?\d+\.\d+)$", t)
    if m: return (round(float(m.group(1)) * 100) + 1, None)
    m = re.match(r"^(-?\d+\.\d+)\s*[-–]\s*(-?\d+\.\d+)$", t)
    if m: return (round(float(m.group(1)) * 100), round(float(m.group(2)) * 100))
    raise ValueError((title, question))

def bucket_prob(lo, hi, mu, s):
    """P(rounded value in [lo, hi]) with X ~ N(mu, s); lo/hi in hundredths."""
    up = 1.0 if hi is None else Phi(((hi + 0.5) / 100 - mu) / s)
    dn = 0.0 if lo is None else Phi(((lo - 0.5) / 100 - mu) / s)
    return up - dn

def rank_probs(prev_vals, mu, s):
    """prev_vals: earlier years' same-month values (degC, 2 dec). Returns P(rank1), P(rank2), P(rank3), P(4+)."""
    v = sorted([round(x * 100) for x in prev_vals], reverse=True)
    v1, v2, v3 = v[0], v[1], v[2]
    ge = lambda t: 1 - Phi(((t - 0.5) / 100 - mu) / s)   # P(rounded X >= t)
    p1 = ge(v1)
    p2 = (ge(v2) - ge(v1)) if v1 > v2 else 0.0
    p3 = (ge(v3) - ge(v2)) if v2 > v3 else 0.0
    p4 = 1 - ge(v3)
    return [p1, p2, p3, p4]
