"""Audit: cluster detail of the thin-book R1 (real-time trigger, 5 s, 50 USD, sharing) for chosen families.
Usage: python3 -I a3_weather.py <sample_cache.json> <cache_tapes> <universe.json> fam..."""
import sys, json, collections
sys.argv = sys.argv[:4] + ["/dev/null"] + sys.argv[4:]
sys.path.insert(0, "/home/user/polymarket-lab/studies/gaps/exchange_sweep_tapes/audit")
import a2_sweep as A
fams = sys.argv[5:]
sample = json.load(open(sys.argv[1]))
for fam in fams:
    ms = [m for m in sample if m["fam"] == fam]
    for thin in (False, True):
        per = collections.defaultdict(float); part = {}; nf = collections.Counter()
        for m in ms:
            for e in A.events(A.load(m["cid"]), m, thin):
                if e["r1"] is not None:
                    per[e["ev"]] += e["r1"]; part[e["ev"]] = e["part"]; nf[e["ev"]] += e["r1f"]
        tot = sum(per.values()); top = sorted(per.items(), key=lambda kv: -abs(kv[1]))[:3]
        pos = sum(v for v in per.values() if v > 0)
        print(fam, "thin" if thin else "protocol", "total", round(tot, 1), "per_wk", round(tot / A.W, 2), "clusters", len(per),
              "with fills", sum(1 for v in nf.values() if v), "top3", [(k[:45], round(v, 1)) for k, v in top],
              "without top1", round(tot - top[0][1], 1) if top else 0, "without top3", round(tot - sum(v for _, v in top), 1))
