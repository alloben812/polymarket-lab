import collections
import numpy as np


def cluster(row):
    return f"{row['family']}|{int(row['P']) // 3600}"


def placed(rows):
    return [r for r in rows if r["status"] == "placed" and r.get("net") is not None]


def d1(rows):
    p = placed(rows)
    return (sum(r["net"] for r in p) / len(p) if p else float("nan")), len(p)


def boot_p5(rows, draws=2000, seed=7):
    p = placed(rows)
    cl = collections.defaultdict(lambda: [0.0, 0])
    for r in p:
        c = cl[cluster(r)]
        c[0] += r["net"]; c[1] += 1
    if not cl:
        return float("nan"), 0
    S = np.array([v[0] for v in cl.values()]); N = np.array([v[1] for v in cl.values()], dtype=float)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(S), size=(draws, len(S)))
    means = S[idx].sum(1) / N[idx].sum(1)
    return float(np.percentile(means, 5)), len(S)


def d3(rows):
    p = placed(rows)
    tot = sum(r["net"] for r in p)
    byf = collections.defaultdict(float)
    byc = collections.defaultdict(float)
    for r in p:
        byf[r["family"]] += r["net"]; byc[cluster(r)] += r["net"]
    if not p:
        return float("nan"), float("nan"), "", []
    fbig = max(byf, key=byf.get)
    top3 = sorted(byc, key=byc.get, reverse=True)[:3]
    return tot - byf[fbig], tot - sum(byc[c] for c in top3), fbig, [(c, round(byc[c], 2)) for c in top3]


def summary(rows):
    m, n = d1(rows)
    p5, k = boot_p5(rows)
    a, b, fbig, top3 = d3(rows)
    return {"n": n, "clusters": k, "D1": m, "D2": p5, "total": sum(r["net"] for r in placed(rows)), "D3_no_family": a, "D3_no_top3": b, "fam_removed": fbig}
