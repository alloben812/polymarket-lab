"""Step 5: tapes of the modal markets (liveness check 3; NOTES_IMPL.md section 4). Usage: s5_tapes.py <period> <main|weather> [pagecap]
Needed: modal market of every ladder with >= 3 buckets at T and modal print in the wide band 0.40..0.90, for H = 24 h and 6 h.
Sources in order: own cache, on-disk tapes of earlier studies (accepted if complete or if the oldest row is at or before T - 6 h),
data-api /v2/trades newest first (cursor, 1000 rows a page, stop when the oldest row is at or before T - 6 h; page cap).
Cache rows keep only (t, Yes-equivalent price, size): no wallet fields."""
import gzip, json, os, sys, collections
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from net import request, DATA
from lib import *
from engine import Ctx

D = ROOT / "data"
TAPES = DATA / "tapes"
API = "https://data-api.polymarket.com/v2/trades"


def disk(cid, yes_token, yi):
    """-> (rows [(t, p_yes, size)], complete) or None"""
    p = D / "gaps_counter" / "tapes" / f"{cid}.json.gz"
    if p.exists():
        rows = json.load(gzip.open(p))
        return [(r["t"], r["p"] if r["tok"] == yes_token else 1 - r["p"], r["s"]) for r in rows], True, "gaps_counter"
    p = D / "gaps_econ" / "tapes" / f"{cid}.json.gz"
    if p.exists():
        o = json.load(gzip.open(p))
        return [(r[0], r[4] if r[2] == yi else 1 - r[4], r[5]) for r in o["rows"]], o["status"] == "complete", "gaps_econ"
    p = D / "econ_tapes" / f"{cid}.json"
    if p.exists():
        rows = json.load(open(p))
        return [(r[0], r[4] if r[3] == yi else 1 - r[4], r[5]) for r in rows], False, "econ_tapes"
    p = D / "culture_tapes" / f"{cid}.json.gz"
    if p.exists():
        rows = json.load(gzip.open(p))
        return [(r["t"], r["p"] if r["o"] == "Yes" else 1 - r["p"], r["s"]) for r in rows], False, "culture_tapes"
    return None


def fetch(cid, yes_token, yi, lo, cap):
    rows, cur, pages = [], None, 0
    while True:
        q = f"{API}?condition={cid}&limit=1000" + (f"&cursor={cur}" if cur else "")
        d = request(q)
        pages += 1
        data = d.get("data") or []
        rows += [(int(x["timestamp"]), (float(x["price"]) if x["token_id"] == yes_token else 1 - float(x["price"])), float(x["size"])) for x in data]
        pg = d.get("pagination") or {}
        cur = pg.get("next_cursor")
        if not data or not pg.get("has_more") or not cur:
            return rows, True, pages
        if min(int(x["timestamp"]) for x in data) <= lo:
            return rows, False, pages
        if pages >= cap:
            return rows, False, pages


def main():
    period, group = sys.argv[1], sys.argv[2]
    cap = int(sys.argv[3]) if len(sys.argv) > 3 else 15
    hs = [int(x) for x in sys.argv[4].split(",")] if len(sys.argv) > 4 else [24, 6]
    ctx = Ctx()
    need = {}
    for r in ctx.ladders(period, group):
        for H in hs:
            st = ctx.state(r, H)
            if st["n"] >= 3 and 0.40 <= st["modal"]["print"] <= 0.90:
                m = st["modal"]
                lo = st["T"] - 6 * 3600
                v = need.setdefault(m["cid"], {"tok": m["tok"], "yi": m["yi"], "lo": lo, "P": st["P"]})
                v["lo"] = min(v["lo"], lo)
    todo = sorted(need.items(), key=lambda kv: kv[1]["P"])
    print("period", period, group, "modal markets needing tapes", len(todo), flush=True)
    n_disk = n_fetch = n_cached = 0
    for cid, v in todo:
        out = TAPES / f"{cid}.json.gz"
        if out.exists():
            old = json.load(gzip.open(out))
            if old["complete"] or old["oldest"] <= v["lo"]:
                n_cached += 1
                continue
        dk = disk(cid, v["tok"], v["yi"])
        src = None
        if dk is not None:
            rows, complete, src = dk
            oldest = min((r[0] for r in rows), default=10 ** 12)
            if not (complete or oldest <= v["lo"]):
                dk = None
        if dk is None:
            rows, complete, pages = fetch(cid, v["tok"], v["yi"], v["lo"], cap)
            src = f"api:{pages}p"
            n_fetch += 1
        else:
            n_disk += 1
        oldest = min((r[0] for r in rows), default=10 ** 12)
        with gzip.open(str(out) + ".tmp", "wt") as f:
            json.dump({"cid": cid, "rows": sorted(rows, reverse=True), "complete": bool(complete), "oldest": oldest, "src": src}, f)
        os.replace(str(out) + ".tmp", out)
        if (n_disk + n_fetch) % 20 == 0:
            print("disk", n_disk, "fetched", n_fetch, "cached", n_cached, flush=True)
    print("DONE disk", n_disk, "fetched", n_fetch, "cached", n_cached, flush=True)


if __name__ == "__main__":
    main()
