"""Step 1: universe, families, ranked sample (no trade data). Usage: python3 -I s1_select.py
Reads data/gaps_calibration_map/listing (gamma listing, closed markets with volume >= 500, endDate Aug 25 - Dec 4)."""
import collections, glob, gzip, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from families import raw_family, parent

ROOT = HERE.parents[2]
D = ROOT / "data" / "exchange_sweep_tapes"
CAP = 150
MIN_MARKETS = 200
LO, HI, SPLIT = "2026-09-01", "2026-11-29", "2026-10-16"


def closed_day(r):
    return (r.get("closedTime") or r.get("endDate") or "")[:10]


def main():
    rows = {}
    for p in sorted(glob.glob(str(ROOT / "data/gaps_calibration_map/listing/*.jsonl.gz"))):
        for l in gzip.open(p, "rt"):
            r = json.loads(l)
            rows[r["cid"]] = r
    uni = [r for r in rows.values() if LO <= closed_day(r) <= HI and r.get("cid")]
    pilot = [r for r in rows.values() if "2026-08-25" <= closed_day(r) <= "2026-08-31" and r.get("cid")]
    for r in uni + pilot:
        r["fam"] = raw_family(r)
    # merge small families into parents, repeated until stable
    for _ in range(4):
        cnt = collections.Counter(r["fam"] for r in uni)
        small = {f for f, n in cnt.items() if n < MIN_MARKETS}
        if not small:
            break
        for r in uni + pilot:
            if r["fam"] in small:
                r["fam"] = parent(r["fam"]) if parent(r["fam"]) != r["fam"] else "other"
    cnt = collections.Counter(r["fam"] for r in uni)
    vol = collections.Counter()
    for r in uni:
        vol[r["fam"]] += r.get("vol") or 0
    by = collections.defaultdict(list)
    for r in uni:
        by[r["fam"]].append(r)
    sample = []
    for f, lst in by.items():
        lst.sort(key=lambda r: -(r.get("vol") or 0))
        for i, r in enumerate(lst[:CAP]):
            sample.append({"cid": r["cid"], "slug": r["slug"], "fam": f, "rank": i + 1, "vol": r.get("vol"),
                           "event": r.get("event"), "closed": r.get("closedTime") or r.get("endDate"),
                           "part": "early" if closed_day(r) < SPLIT else "late", "outcomes": r.get("outcomes"),
                           "feeRate": r.get("feeRate"), "negRisk": r.get("negRisk"), "smt": r.get("sportsMarketType"),
                           "tags": r.get("tags"), "op": r.get("op")})
    D.mkdir(parents=True, exist_ok=True)
    json.dump(sample, open(D / "sample.json", "w"))
    uni_out = {f: {"markets": cnt[f], "volume": round(vol[f]), "sample_markets": min(cnt[f], CAP),
                   "sample_volume": round(sum((r.get("vol") or 0) for r in sorted(by[f], key=lambda r: -(r.get("vol") or 0))[:CAP]))}
               for f in sorted(cnt)}
    json.dump({"window": [LO, HI], "markets": len(uni), "volume": round(sum(vol.values())), "families": uni_out},
              open(HERE / "out" / "universe.json", "w"), indent=1)
    # pilot: top-2 by volume of 15 families, closed Aug 25-31 (outside the sample window)
    pby = collections.defaultdict(list)
    for r in pilot:
        pby[r["fam"]].append(r)
    pl = []
    for f in sorted(pby):
        pby[f].sort(key=lambda r: -(r.get("vol") or 0))
    fams = sorted(pby, key=lambda f: -sum(r.get("vol") or 0 for r in pby[f]))[:15]
    for f in fams:
        for r in pby[f][:2]:
            pl.append({"cid": r["cid"], "slug": r["slug"], "fam": f, "rank": 0, "vol": r.get("vol"), "event": r.get("event"),
                       "closed": r.get("closedTime") or r.get("endDate"), "part": "pilot", "outcomes": r.get("outcomes"),
                       "feeRate": r.get("feeRate"), "negRisk": r.get("negRisk"), "smt": r.get("sportsMarketType"),
                       "tags": r.get("tags"), "op": r.get("op")})
    json.dump(pl, open(D / "pilot.json", "w"))
    print("universe", len(uni), "families", len(cnt), "sample", len(sample), "pilot", len(pl))
    for f in sorted(cnt, key=lambda f: -cnt[f]):
        print(f"{f:28s} {cnt[f]:7d} {vol[f]/1e6:10.1f}M")


if __name__ == "__main__":
    main()
