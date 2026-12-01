"""Stage 2 (after the restart): data-API match check, per-event fills, accounts with lazy tape fetching, deciding numbers.
NOTES_IMPL.frozen.md sections 5-6 are followed; the changes are in NOTES_IMPL.md section "After the restart".
usage: python3 -I sim2.py [--stop HH:MM]   (stop = UTC clock time after which no new API request is made)
Prices are integers x 10000; times epoch ms. Writes data/.../state2.pkl (everything report2.py needs)."""
import sys, os, json, math, collections, hashlib, glob, heapq, pickle, time
import numpy as np
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib, net
D = lib.D
PS = lib.PS
BS = (50, 200)
CAP = 200.0
SIX_H = lib.SIX_H
U = pd.read_parquet(D + "universe_all.parquet").set_index("cid")
CAND_S = sorted(json.load(open("/home/user/polymarket-lab/data/soccer_follow_books/planned_hours.json"))["candidates"])
CAND_F = sorted(json.load(open(D + "candidate_hours_F.json")))


def hday(a, b):
    f = lambda t: pd.Timestamp(t.replace("T", " ") + ":00", tz="UTC")
    return (f(b) - f(a)) / pd.Timedelta(days=1)


DAYS = {"S": hday(CAND_S[0], CAND_S[-1]), "F": hday(CAND_F[0], CAND_F[-1])}
NCAND = {"S": len(CAND_S), "F": len(CAND_F)}

# ---------------------------------------------------------------- tapes
_tape_cache = {}


def tape_path(cid):
    return D + f"tapes/{cid}.json"


def get_tape(cid):
    if cid in _tape_cache:
        return _tape_cache[cid]
    fn = tape_path(cid)
    t = json.load(open(fn)) if os.path.exists(fn) else None
    _tape_cache[cid] = t
    return t


def fetch_tape(cid, back_to_ms):
    """data API trades of the market, newest first, back to back_to - 60 s; no wallet or profile fields are kept"""
    out, cur, pages, ok = [], None, 0, True
    while True:
        u = f"https://data-api.polymarket.com/v2/trades?condition={cid}&limit=1000&taker_only=true&filter_amount=0" + (f"&cursor={cur}" if cur else "")
        b = net.get(u)
        pages += 1
        if b is None:
            ok = False; break
        d = json.loads(b)
        for x in d["data"]:
            out.append(dict(side=x["side"], price=x["price"], size=x["size"], ts=x["timestamp"], token=x["token_id"], oi=x["outcome_index"]))
        cur = (d.get("pagination") or {}).get("next_cursor")
        if not d["data"] or not cur or min(x["timestamp"] for x in d["data"]) < back_to_ms / 1000 - 60 or pages > 80:
            break
    t = dict(cid=cid, rows=out if ok else None, pages=pages, complete=bool(ok and not cur), back_to=back_to_ms, hit_page_cap=pages > 80)
    json.dump(t, open(tape_path(cid), "w"))
    _tape_cache[cid] = t
    return t


# ---------------------------------------------------------------- items
def dedupe_pairs(items):
    """items sorted by (rt, ts, ro): (rt, ts, ro, size, tok, px). A print on the other token within 1 s with equal size and the same side price counts once (the earlier stays)."""
    out = []
    recent = collections.defaultdict(list)
    ndup = 0
    for it in items:
        rt, ts, ro, sz, tok, px = it
        lst = recent.get((round(sz, 4), px, 1 - tok))
        hit = None
        if lst:
            for j, r in enumerate(lst):
                if abs(rt - r) <= 1000:
                    hit = j; break
        if hit is not None:
            lst.pop(hit); ndup += 1
            continue
        recent[(round(sz, 4), px, tok)].append(rt)
        out.append(it)
    return out, ndup


def arch_items(e):
    """eligible archive prints of the side after t0 up to the coverage end (the order end is applied later)"""
    pr = e["prints"]
    t0 = e["t0"]
    items = []
    if pr.shape[1]:
        rt, ts, ro, asset, price, size, buy = pr
        for j in range(pr.shape[1]):
            if rt[j] <= t0: continue
            if int(asset[j]) == e["side_asset"]:
                if buy[j] < 0.5: items.append((int(rt[j]), int(ts[j]), int(ro[j]), float(size[j]), 1, int(price[j])))
            else:
                if buy[j] > 0.5: items.append((int(rt[j]), int(ts[j]), int(ro[j]), float(size[j]), 0, 10000 - int(price[j])))
    items.sort()
    return dedupe_pairs(items)


def api_items(e, tape):
    r = U.loc[e["cid"]]
    tside = r.tok0 if e["side_token"] == 0 else r.tok1
    tother = r.tok1 if e["side_token"] == 0 else r.tok0
    items = []
    for k, x in enumerate(tape["rows"]):
        tms = int(x["ts"]) * 1000
        if tms <= max(e["t0"], e["h1"]): continue
        px = int(round(float(x["price"]) * 10000))
        if x["token"] == tside and x["side"] == "SELL": items.append((tms, tms, k, float(x["size"]), 1, px))
        elif x["token"] == tother and x["side"] == "BUY": items.append((tms, tms, k, float(x["size"]), 0, 10000 - px))
    items.sort()
    return dedupe_pairs(items)


def tick_units(e):
    if e["part"] == "F" and e.get("tick_recorded"):
        return e["tick_recorded"]
    return e["tick_inferred"]


def event_sim(e, api_usable):
    """per event: order end, eligible items per level; cells: dict (p,B) -> placement / fills. Needs tape: flag when the end lies after the coverage and no tape is present."""
    tape = get_tape(e["cid"]) if api_usable else None
    has_tape = bool(tape is not None and tape.get("rows") is not None)
    end, why = lib.order_end(e, api_usable)
    s = dict(end=end, why=why, has_tape=has_tape, need_tape=False, censored=False)
    if end <= e["t0"]:
        s["closed_before_t0"] = True
    it_a, dup_a = arch_items(e)
    it_a = [x for x in it_a if x[0] <= end + (1000 if why == "book_exit" else 0)]
    it_p, dup_p = [], 0
    if end > e["h1"]:
        if api_usable and has_tape:
            it_p, dup_p = api_items(e, tape)
            it_p = [x for x in it_p if x[0] <= end]
            mn = min((int(x["ts"]) for x in tape["rows"]), default=None)
            s["partial"] = bool((not tape["complete"]) and mn is not None and mn * 1000 > e["h1"])
        else:
            s["censored"] = True
            s["need_tape"] = bool(api_usable and tape is None)
    s["n_arch"] = len(it_a); s["n_api"] = len(it_p); s["dups"] = dup_a + dup_p
    tk = tick_units(e)
    cells = {}
    for p in PS:
        if p % tk != 0:
            cells[p] = dict(placed=False, reason="tick"); continue
        if e["best_ask_X"] is not None and e["best_ask_X"] <= p:
            cells[p] = dict(placed=False, reason="cross"); continue
        ahead = float(e["ahead"][p])
        c = dict(placed=True, reason="", ahead=ahead)
        for lab, ah in (("q", ahead), ("r", 0.0)):
            cum = 0.0; ca = 0.0; tfirst = None
            for src, lst in ((0, it_a), (1, it_p)):
                for (rt, ts, ro, sz, tok, px) in lst:
                    if px > p: continue
                    cum += sz
                    if src == 0: ca += sz
                    if tfirst is None and cum > ah: tfirst = rt
            c["tot_" + lab] = cum; c["arch_" + lab] = ca; c["tfirst_" + lab] = tfirst
        cells[p] = c
    s["cells"] = cells
    return s


def fills(e, sim, p, B, lab="q"):
    c = sim["cells"][p]
    sh = math.floor(100 * B / (p / 10000)) / 100
    ah = c["ahead"] if lab == "q" else 0.0
    f = min(sh, max(0.0, c["tot_" + lab] - ah))
    fa = min(sh, max(0.0, c["arch_" + lab] - ah))
    return sh, f, fa, (f - fa)


def run_account(orders, B, p, lab="q"):
    """orders: list of dicts with ev, sim. one account of 200 USD. returns list of (order, taken, filled, net)"""
    cash = CAP
    heap = []
    seq = 0
    res = []
    for o in sorted(orders, key=lambda o: (o["e"]["t0"], o["e"]["q"], o["e"]["cid"])):
        e, s = o["e"], o["sim"]
        t0 = e["t0"]
        while heap and heap[0][0] <= t0:
            cash += heapq.heappop(heap)[2]
        if cash + 1e-9 < B:
            res.append((o, False, 0.0, 0.0)); continue
        sh, f, fa, fp = fills(e, s, p, B, lab)
        cost = f * p / 10000
        won = e["won"] == 1
        payout = f if won else 0.0
        closed = e["closed_ms"] if e["closed_ms"] is not None else e["q"] + SIX_H
        end = max(s["end"], t0)
        cash -= B
        seq += 1; heapq.heappush(heap, (end, seq, B - cost))
        seq += 1; heapq.heappush(heap, (max(closed, end), seq, payout))
        res.append((o, True, f, payout - cost))
    return res


def scale(part, nproc):
    return NCAND[part] / nproc[part] / DAYS[part]


def validation_set(evs):
    c = [e for e in evs if e["alive"] and e["prints"].shape[1] >= 5]
    return sorted(c, key=lambda e: hashlib.sha1(e["cid"].encode()).hexdigest())[:20]


def match_check(evs):
    rows = []
    vt = vm = vs = 0
    pairs = 0
    for e in validation_set(evs):
        t = get_tape(e["cid"])
        if t is None or t.get("rows") is None or t["back_to"] > e["h0"]:
            continue
        r = U.loc[e["cid"]]
        pr = e["prints"]
        n = k = ks = 0
        seen = collections.Counter()
        for x in t["rows"]:
            tms = int(x["ts"]) * 1000
            if not (e["h0"] <= tms <= e["h1"]): continue
            n += 1
            px = int(round(float(x["price"]) * 10000)); sz = float(x["size"])
            tok = 0 if x["token"] == r.tok0 else 1
            asset = 2 * e["m"] + tok; other = 2 * e["m"] + 1 - tok
            ok = sok = False
            for j in range(pr.shape[1]):
                if abs(pr[1][j] - tms) > 2000: continue
                if abs(pr[5][j] - sz) > max(1e-6, 1e-3 * sz): continue
                same = int(pr[3][j]) == asset and int(pr[4][j]) == px
                mir = int(pr[3][j]) == other and int(pr[4][j]) == 10000 - px
                if same or mir:
                    ok = True
                    if same and (("BUY" if pr[6][j] > 0.5 else "SELL") == x["side"]): sok = True
                    if mir and (("BUY" if pr[6][j] > 0.5 else "SELL") != x["side"]): sok = True
                    if sok: break
            k += ok; ks += sok
            seen[(round(sz, 4), px if tok == 1 else 10000 - px, int(x["ts"]))] += 1
        rows.append(dict(cid=e["cid"], part=e["part"], fam=e["fam"], api_in_coverage=n, matched=k, matched_with_side=ks, archive_prints=int(pr.shape[1]), pages=t["pages"], complete=t["complete"]))
        vt += n; vm += k; vs += ks
    return rows, vt, vm, vs


def main():
    stop = None
    if "--stop" in sys.argv:
        stop = sys.argv[sys.argv.index("--stop") + 1]
    evs, summ, dropped = lib.load_events()
    evs.sort(key=lambda e: (e["q"], e["cid"]))
    nproc = collections.Counter(s["part"] for s in summ)
    print("events", len(evs), "alive", sum(e["alive"] for e in evs), "processed hours", dict(nproc), flush=True)

    def now_ok():
        return stop is None or time.strftime("%H:%M", time.gmtime()) < stop

    # ---- validation tapes
    for e in validation_set(evs):
        t = get_tape(e["cid"])
        if (t is None or t.get("rows") is None or t["back_to"] > e["h0"]) and now_ok():
            fetch_tape(e["cid"], e["h0"])
    vrows, vt, vm, vs = match_check(evs)
    share = vm / vt if vt else None
    api_usable = bool(vt) and share >= 0.90
    print("match", vm, vt, share, "with side", vs, "validation markets", len(vrows), "usable", api_usable, flush=True)
    alive = [e for e in evs if e["alive"]]
    rounds = 0
    while True:
        rounds += 1
        sims = {e["cid"]: event_sim(e, api_usable) for e in alive}
        need = collections.OrderedDict()
        for B in BS:
            for p in PS:
                ords = [dict(e=e, sim=sims[e["cid"]]) for e in alive if sims[e["cid"]]["cells"][p]["placed"]]
                for (o, taken, f, net) in run_account(ords, B, p):
                    if taken and o["sim"]["need_tape"]:
                        need[o["e"]["cid"]] = o["e"]
        print("round", rounds, "need tapes", len(need), time.strftime("%H:%M:%S", time.gmtime()), flush=True)
        if not need or not api_usable:
            break
        n = 0
        try:
            for cid, e in need.items():
                if not now_ok():
                    print("stop time reached", flush=True); break
                if get_tape(cid) is not None: continue
                fetch_tape(cid, e["h1"]); n += 1
                if n % 50 == 0: print("  fetched", n, "of", len(need), time.strftime("%H:%M:%S", time.gmtime()), flush=True)
        except net.Forbidden as ex:
            print("403 final for host", ex, flush=True); api_usable = False; break
        if n == 0:
            break
    # tapes that failed (rows None) stay censored: need_tape stays True only for events without any tape file
    pickle.dump(dict(api_usable=api_usable, share=share, vt=vt, vm=vm, vs=vs, vrows=vrows, nproc=dict(nproc), rounds=rounds, final_need=list(need)), open(D + "state2.pkl", "wb"))
    print("done", flush=True)


if __name__ == "__main__":
    main()
