import os, glob, gzip, pickle, json, hashlib
D = os.path.abspath(os.path.dirname(os.path.abspath(__file__)) + "/../../../../data/r02_sports_postgame_bid") + "/"
PS = (9900, 9950, 9970, 9990)
SIX_H = 6 * 3600000

def load_events():
    """all stage-1 events of both parts, one per market (the earliest q within a part), plus hour summaries"""
    evs, summ = [], []
    for f in sorted(glob.glob(D + os.environ.get("R02_EVDIR", "ev") + "/*.pkl.gz")):
        d = pickle.load(gzip.open(f, "rb"))
        summ.append(d["summary"]); evs += d["events"]
    best = {}
    dropped = []
    for e in sorted(evs, key=lambda e: (e["q"], e["cid"])):
        if e["cid"] in best:
            dropped.append(e); continue
        best[e["cid"]] = e
    return list(best.values()), summ, dropped

def order_end(e, api_usable=True):
    """(end_cov, end_full): the order end inside the coverage window and the end including the API-tape window; times in ms.
    end reason strings are returned as the third element."""
    cands = []
    q = e["q"]
    if e["exit_t"] is not None: cands.append((e["exit_t"], "book_exit"))
    if e["res_rt"] is not None: cands.append((e["res_rt"], "resolved_row"))
    if e["closed_ms"] is not None: cands.append((e["closed_ms"], "closed"))
    cands.append((q + SIX_H, "six_h"))
    t, why = min(cands)
    if not api_usable and t > e["h1"]:
        t, why = e["h1"], "coverage_end"
    return t, why
