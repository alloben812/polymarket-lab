"""Step 4: r_eff, clusters, per-family tables (protocol.md). Usage:
python3 -I s4_report.py <sample.json> <tapes_dir> <events.jsonl.gz> <out_dir>"""
import collections, gzip, json, os, sys
import numpy as np

SAMPLE, TAPES, EVENTS, OUT = sys.argv[1:5]
WEEKS = {"all": 90 / 7, "early": 45 / 7, "late": 45 / 7}
BNAMES = ["0-1", "1-2", "2-5", "5-10", "10-30", "30-120", "120-600"]
RULES, DELAYS, BUDGETS = ["UB", "R1", "R2"], [1, 2, 5, 10, 30], [20, 50]
rng = np.random.default_rng(20261130)


def boot(vals, n=2000):
    v = np.asarray(vals, float)
    if len(v) == 0:
        return [0.0, 0.0]
    idx = rng.integers(0, len(v), size=(n, len(v)))
    s = v[idx].sum(1)
    return [round(float(np.percentile(s, 5)), 2), round(float(np.percentile(s, 95)), 2)]


def main():
    sample = json.load(open(SAMPLE))
    by_cid = {m["cid"]: m for m in sample}
    fam_n = collections.Counter(m["fam"] for m in sample)
    st = {}
    for l in open(os.path.join(TAPES, "status.jsonl")):
        r = json.loads(l)
        st[r["cid"]] = r
    done = collections.defaultdict(set)
    for cid, r in st.items():
        done[r["fam"]].add(r["rank"])
    r_eff = 0
    for r in range(1, 151):
        if all(set(range(1, min(r, fam_n[f]) + 1)) <= done[f] for f in fam_n):
            r_eff = r
        else:
            break
    if len(sys.argv) > 5:  # testing only: force r_eff
        r_eff = int(sys.argv[5])
    used = {cid for cid, r in st.items() if "rows" in r and r["rank"] <= r_eff}
    failed = [cid for cid, r in st.items() if "err" in r and r["rank"] <= r_eff]
    evs = [json.loads(l) for l in gzip.open(EVENTS, "rt")]
    evs = [e for e in evs if e["cid"] in used]
    # clusters: same event slug within 120 s of cluster start; then same family + same t0 second merged
    parent = {}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for i, e in enumerate(evs):
        parent[i] = i
    byslug = collections.defaultdict(list)
    for i, e in enumerate(evs):
        byslug[(e["fam"], e["event"] or e["cid"])].append(i)
    for k, lst in byslug.items():
        lst.sort(key=lambda i: evs[i]["t0"])
        start, head = None, None
        for i in lst:
            if start is None or evs[i]["t0"] - start > 120:
                start, head = evs[i]["t0"], i
            else:
                union(i, head)
    bysec = collections.defaultdict(list)
    for i, e in enumerate(evs):
        bysec[(e["fam"], e["t0"])].append(i)
    for lst in bysec.values():
        for i in lst[1:]:
            union(i, lst[0])
    for i, e in enumerate(evs):
        e["cl"] = find(i)

    fams = sorted(fam_n)
    res = {}
    wallet_fam = collections.defaultdict(dict)
    for f in fams:
        mk = [cid for cid in used if by_cid[cid]["fam"] == f]
        E = [e for e in evs if e["fam"] == f]
        C = [e for e in E if e["conf"]]
        row = {"family": f, "markets_in_family": None, "markets": len(mk),
               "markets_truncated": sum(1 for c in mk if st[c].get("cut", st[c].get("truncated"))),
               "markets_no_wallet": sum(1 for c in mk if st[c].get("no_wallet")),
               "rows": sum(st[c]["rows"] for c in mk), "usd_fetched": round(sum(st[c]["usd"] for c in mk)),
               "volume_of_markets": round(sum(by_cid[c]["vol"] or 0 for c in mk)),
               "coverage_usd_share": None,
               "events": len(E), "confirmed": len(C), "reverted": len(E) - len(C),
               "clusters": len({e["cl"] for e in E}), "clusters_confirmed": len({e["cl"] for e in C}),
               "events_per_week": round(len(E) / WEEKS["all"], 2)}
        for part in ("early", "late"):
            row[f"events_{part}"] = sum(1 for e in E if e["part"] == part)
            row[f"confirmed_{part}"] = sum(1 for e in C if e["part"] == part)
        prof = np.zeros(7); usd = np.zeros(7)
        for e in C:
            prof += e["stale_prof"]; usd += e["stale_usd"]
        row["coverage_usd_share"] = round(row["usd_fetched"] / row["volume_of_markets"], 3) if row["volume_of_markets"] else None
        row["stale_profit_by_bucket"] = dict(zip(BNAMES, [round(x, 2) for x in prof]))
        row["stale_usd_by_bucket"] = dict(zip(BNAMES, [round(x, 2) for x in usd]))
        tot = prof.sum()
        row["stale_profit_total"] = round(float(tot), 2)
        row["stale_profit_after5s"] = round(float(prof[3:].sum()), 2)
        row["stale_usd_after5s"] = round(float(usd[3:].sum()), 2)
        row["stale_profit_after5s_per_week"] = round(float(prof[3:].sum()) / WEEKS["all"], 2)
        row["share_first_1s"] = round(float(prof[0] / tot), 3) if tot > 0 else None
        row["share_first_2s"] = round(float(prof[:2].sum() / tot), 3) if tot > 0 else None
        for part in ("early", "late"):
            p5 = sum(sum(e["stale_prof"][3:]) for e in C if e["part"] == part)
            row[f"stale_profit_after5s_{part}"] = round(p5, 2)
        clp = collections.Counter()
        for e in C:
            clp[e["cl"]] += sum(e["stale_prof"][3:])
        pos = [v for v in clp.values()]
        row["after5s_top_cluster_share"] = round(max(pos) / sum(pos), 3) if pos and sum(pos) > 0 else None
        row["after5s_top2_cluster_share"] = round(sum(sorted(pos)[-2:]) / sum(pos), 3) if pos and sum(pos) > 0 else None
        row["after5s_ci90"] = boot(pos)
        # wallets
        wp = collections.Counter(); wdt = collections.defaultdict(list)
        for e in C:
            for dt, w, pr, u in e["sp"]:
                wp[w] += pr; wdt[w].append(dt)
        row["wallets"] = len(wp)
        tp = sum(v for v in wp.values() if v > 0)
        top = [w for w, _ in wp.most_common(5)]
        row["top3_share"] = round(sum(wp[w] for w in top[:3]) / tp, 3) if tp > 0 else None
        row["top3_median_dt"] = float(np.median([d for w in top[:3] for d in wdt[w]])) if top else None
        row["top3_wallets"] = [{"w": w[:8], "profit": round(wp[w], 2), "median_dt": float(np.median(wdt[w])), "prints": len(wdt[w])}
                               for w in top[:3]]
        for w in top:
            wallet_fam[w][f] = round(wp[w], 2)
        # small-taker simulations
        sims = {}
        for R in RULES:
            for d in DELAYS:
                for B in BUDGETS:
                    for sh in (1, 0):
                        key = f"{R}|{d}|{B}|{sh}"
                        rows = [(e, e["sims"][key]) for e in E if key in e["sims"]]
                        filled = [(e, s) for e, s in rows if s[1] > 0]
                        tot_p = sum(s[0] for _, s in rows)
                        o = {"pnl": round(tot_p, 2), "per_week": round(tot_p / WEEKS["all"], 2), "orders_filled": len(filled),
                             "events_tried": len(rows), "cost": round(sum(s[1] for _, s in rows), 2)}
                        for part in ("early", "late"):
                            o[part] = round(sum(s[0] for e, s in rows if e["part"] == part), 2)
                        if d == 5 and B == 50:
                            cl = collections.Counter()
                            for e, s in rows:
                                cl[e["cl"]] += s[0]
                            vals = list(cl.values())
                            o["ci90"] = boot(vals)
                            o["clusters_filled"] = len({e["cl"] for e, s in filled})
                            pv = [v for v in vals if v > 0]
                            o["top_cluster_share"] = round(max(vals) / tot_p, 3) if tot_p > 0 and vals else None
                        sims[key] = o
        row["sims"] = sims
        # decision rule
        ok1 = row["stale_profit_after5s_per_week"] >= 25
        ok2 = False
        for R in ("R1", "R2"):
            o = sims[f"{R}|5|50|1"]
            if o["early"] > 0 and o["late"] > 0 and o["ci90"][0] > 0 and (o["top_cluster_share"] or 1) <= 0.30 and o["clusters_filled"] >= 10:
                ok2 = True
        row["decision"] = {"after5s_ge_25_per_week": ok1, "realtime_rule_passes": ok2, "pass": bool(ok1 and ok2)}
        res[f] = row
    recurring = {w[:8]: fs for w, fs in wallet_fam.items() if len(fs) >= 3}
    uni = json.load(open(os.path.join(OUT, "universe.json")))
    for f in fams:
        res[f]["markets_in_family"] = uni["families"][f]["markets"]
        res[f]["volume_in_family"] = uni["families"][f]["volume"]
    order = sorted(fams, key=lambda f: -res[f]["stale_profit_after5s"])
    json.dump([res[f] for f in order], open(os.path.join(OUT, "families.json"), "w"), indent=0)
    allv = sum(res[f]["volume_of_markets"] for f in fams)
    summ = {"status": "partial: sample per protocol Amendment 1 (lab caches) after the API refused the planned download",
            "verdict": "no family passed the decision rule" if not any(res[f]["decision"]["pass"] for f in fams) else "see families_passing",
            "families_lt10_markets": [f for f in fams if res[f]["markets"] < 10],
            "r_eff": r_eff, "markets_used": len(used), "markets_failed": len(failed), "families": len(fams),
            "events": len(evs), "confirmed": sum(1 for e in evs if e["conf"]),
            "clusters": len({e["cl"] for e in evs}),
            "rows": sum(res[f]["rows"] for f in fams), "usd_fetched": sum(res[f]["usd_fetched"] for f in fams),
            "volume_of_markets": allv, "universe_markets": uni["markets"], "universe_volume": uni["volume"],
            "share_markets": round(len(used) / uni["markets"], 4), "share_volume": round(allv / uni["volume"], 4),
            "stale_profit_total": round(sum(res[f]["stale_profit_total"] for f in fams), 2),
            "stale_profit_after5s": round(sum(res[f]["stale_profit_after5s"] for f in fams), 2),
            "families_passing": [f for f in fams if res[f]["decision"]["pass"]],
            "families_after5s_ge_25pw": [f for f in fams if res[f]["decision"]["after5s_ge_25_per_week"]],
            "recurring_wallets": recurring, "order": order}
    json.dump(summ, open(os.path.join(OUT, "summary.json"), "w"), indent=1)
    # deep-dive material: top clusters of the 10 families with most slow money
    dd = {}
    for f in order[:10]:
        C = [e for e in evs if e["fam"] == f and e["conf"]]
        clp = collections.defaultdict(lambda: [0.0, 0.0, []])
        for e in C:
            c = clp[e["cl"]]
            c[0] += sum(e["stale_prof"][3:]); c[1] += sum(e["stale_prof"])
            c[2].append([e["slug"], e["t0"], e["L"], e["P10"], e["J"]])
        top = sorted(clp.values(), key=lambda c: -c[0])[:8]
        dd[f] = [{"after5s": round(c[0], 2), "total": round(c[1], 2), "events": c[2][:4]} for c in top]
    json.dump(dd, open(os.path.join(OUT, "deepdive.json"), "w"), indent=0)
    print("r_eff", r_eff, "markets", len(used), "events", len(evs))


if __name__ == "__main__":
    main()
