"""Unplanned diagnostic (labelled as such in results.md; not used by the decision rule).
Splits the stale prints of measure 2 into (a) prints at least 2c under the market's own price of the previous
5 seconds (a resting order really left behind) and (b) the rest (the price was still on its way and the print was at
the then-current price: continued repricing, later news, the market closing). Reference = median equivalent price of
the moved-to side over prints with stamps in [t-5, t-1]; if none, the last earlier print.
Usage: python3 -I d1_contemporaneous.py <events.jsonl.gz> <tapes_dir> <out.json>"""
import collections, gzip, json, os, sys
import numpy as np

EV, TAPES, OUT = sys.argv[1:4]
BUCKETS = [0, 1, 2, 5, 10, 30, 120, 601]
NAMES = ["0-1", "1-2", "2-5", "5-10", "10-30", "30-120", "120-600"]


def bucket(dt):
    for i in range(7):
        if BUCKETS[i] <= dt < BUCKETS[i + 1]:
            return i


def main():
    evs = [json.loads(l) for l in gzip.open(EV, "rt")]
    by = collections.defaultdict(list)
    for e in evs:
        if e["conf"]:
            by[e["cid"]].append(e)
    agg = collections.defaultdict(lambda: {"left_behind": [0.0] * 7, "moving": [0.0] * 7, "left_behind_usd": [0.0] * 7})
    for cid, lst in by.items():
        rows = json.load(gzip.open(os.path.join(TAPES, f"{cid}.jsonl.gz"), "rt"))
        rows.reverse(); rows.sort(key=lambda r: r[0])
        ts = np.array([r[0] for r in rows])
        for e in lst:
            right = 0 if e["J"] > 0 else 1
            sp_all = np.array([(r[3] if r[2] == right else 1 - r[3]) for r in rows])  # price of the right side implied by each print
            V = e["V"]; t0 = e["t0"]; rate = e["rate"]
            lo = int(np.searchsorted(ts, t0, "left")); hi = int(np.searchsorted(ts, t0 + 600, "right"))
            for k in range(lo, hi):
                t, buy, oi, p, z, w = rows[k]
                if buy == 1 and oi == right:
                    q = p
                elif buy == 0 and oi != right:
                    q = 1 - p
                else:
                    continue
                if q > V - 0.02:
                    continue
                a = int(np.searchsorted(ts, t - 5, "left")); b = int(np.searchsorted(ts, t, "left"))
                if b > a:
                    ref = float(np.median(sp_all[a:b]))
                elif b > 0:
                    ref = float(sp_all[b - 1])
                else:
                    ref = q
                pr = z * (V - q - rate * q * (1 - q))
                bi = bucket(int(t - t0))
                g = agg[e["fam"]]
                if q <= ref - 0.02:
                    g["left_behind"][bi] += pr; g["left_behind_usd"][bi] += q * z
                else:
                    g["moving"][bi] += pr
    out = {}
    for f, g in agg.items():
        out[f] = {k: dict(zip(NAMES, [round(x, 2) for x in v])) for k, v in g.items()}
        out[f]["left_behind_after5s"] = round(sum(g["left_behind"][3:]), 2)
        out[f]["moving_after5s"] = round(sum(g["moving"][3:]), 2)
    json.dump(out, open(OUT, "w"), indent=0)
    for f in sorted(out, key=lambda f: -out[f]["left_behind_after5s"]):
        print(f"{f:26s} left-behind after 5 s {out[f]['left_behind_after5s']:10.0f}   moving after 5 s {out[f]['moving_after5s']:10.0f}")


if __name__ == "__main__":
    main()
