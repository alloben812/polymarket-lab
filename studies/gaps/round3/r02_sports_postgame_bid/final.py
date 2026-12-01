"""Stage 2: fills, accounts, deciding numbers and tables (NOTES_IMPL.md sections 5-6).
usage: python3 -I final.py [evdir_suffix]   reads data/.../ev (stage 1), tapes (data API), writes out/*.csv and out/numbers.json
Prices are integers x 10000; times epoch ms."""
import sys, os, json, math, csv, collections, hashlib, glob, gzip, pickle
import numpy as np
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib
D = lib.D
OUT = os.path.dirname(os.path.abspath(__file__)) + "/out/"
PS = lib.PS
BS = (50, 200)
CAP = 200.0
U = pd.read_parquet(D + "universe_all.parquet").set_index("cid")
CAND_S = sorted(json.load(open(os.path.dirname(os.path.abspath(__file__)) + "/../../../../data/soccer_follow_books/planned_hours.json"))["candidates"])
CAND_F = sorted(json.load(open(D + "candidate_hours_F.json")))
def hday(a, b):
    f = lambda t: pd.Timestamp(t.replace("T", " ") + ":00", tz="UTC")
    return (f(b) - f(a)) / pd.Timedelta(days=1)
DAYS = {"S": hday(CAND_S[0], CAND_S[-1]), "F": hday(CAND_F[0], CAND_F[-1])}
NCAND = {"S": len(CAND_S), "F": len(CAND_F)}

def wilson(k, n, z=1.96):
    if n == 0: return (float("nan"), float("nan"))
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return (c - h, c + h)

def load_tapes():
    t = {}
    for f in glob.glob(D + "tapes/*.json"):
        d = json.load(open(f)); t[d["cid"]] = d
    return t

def tick_units(e):
    """tick in force (1e-4 units): Part F: recorded; Part S (no tick in the pickles): inferred from prices seen."""
    if e["part"] == "F" and e.get("tick_recorded"):
        return e["tick_recorded"]
    return e["tick_inferred"]

def dedupe_pairs(items):
    """items sorted by (rt, ts, ro): (rt, ts, ro, size, tok, pX). A print on the other token within 1 s with equal size and prices summing to 1 (same pX) counts once."""
    out = []
    recent = collections.defaultdict(list)   # (round(size,4), pX, tok) -> [rt]
    for it in items:
        rt, ts, ro, sz, tok, px = it
        k_opp = (round(sz, 4), px, 1 - tok)
        lst = recent.get(k_opp)
        hit = None
        if lst:
            for j, r in enumerate(lst):
                if abs(rt - r) <= 1000:
                    hit = j; break
        if hit is not None:
            lst.pop(hit)
            continue
        recent[(round(sz, 4), px, tok)].append(rt)
        out.append(it)
    return out

def eligible_items(e, tape, api_usable, end, why):
    """eligible taker sells of the side after t0 up to the order end: archive prints inside the coverage and API trades after the coverage (px = side price x 10000)"""
    items = []
    pr = e["prints"]
    t0 = e["t0"]
    lim = end + (1000 if why == "book_exit" else 0)
    if pr.shape[1]:
        rt, ts, ro, asset, price, size, buy = pr
        for j in range(pr.shape[1]):
            if rt[j] <= t0 or rt[j] > lim: continue
            if asset[j] == e["side_asset"]:
                if buy[j] < 0.5: items.append((int(rt[j]), int(ts[j]), int(ro[j]), float(size[j]), 1, int(price[j])))
            else:
                if buy[j] > 0.5: items.append((int(rt[j]), int(ts[j]), int(ro[j]), float(size[j]), 0, 10000 - int(price[j])))
    items.sort()
    items = dedupe_pairs(items)
    n_arch = len(items)
    api = []
    if api_usable and tape is not None and tape.get("rows") is not None and end > e["h1"]:
        r = U.loc[e["cid"]]
        tside = r.tok0 if e["side_token"] == 0 else r.tok1
        tother = r.tok1 if e["side_token"] == 0 else r.tok0
        for x in tape["rows"]:
            tms = int(x["ts"]) * 1000
            if tms <= max(t0, e["h1"]) or tms > end: continue
            px = int(round(float(x["price"]) * 10000))
            if x["token"] == tside and x["side"] == "SELL": api.append((tms, tms, 0, float(x["size"]), 1, px))
            elif x["token"] == tother and x["side"] == "BUY": api.append((tms, tms, 0, float(x["size"]), 0, 10000 - px))
        api.sort()
    return items, api

def simulate(e, tape, api_usable):
    end, why = lib.order_end(e, api_usable)
    items, api = eligible_items(e, tape, api_usable, end, why)
    res = dict(end=end, end_why=why, n_arch=len(items), n_api=len(api))
    cells = {}
    ahead_map = e["ahead"]
    tk = tick_units(e)
    for p in PS:
        for B in BS:
            c = dict(placed=False, reason="", shares=0.0)
            if p % tk != 0:
                c["reason"] = "tick"
            elif e["best_ask_X"] is not None and e["best_ask_X"] <= p:
                c["reason"] = "cross"
            else:
                sh = math.floor(100 * B / (p / 10000)) / 100
                c["placed"] = True; c["shares"] = sh
                ahead = ahead_map[p] if isinstance(ahead_map, dict) and p in ahead_map else ahead_map[str(p)]
                for lab, ah in (("q", ahead), ("r09", 0.0)):
                    cum = 0.0; filled = 0.0; t_first = None; from_api = 0.0; arch_f = 0.0
                    prev = 0.0
                    for src, lst in (("a", items), ("p", api)):
                        for (rt, ts, ro, sz, tok, px) in lst:
                            if px > p: continue
                            cum += sz
                            nf = min(sh, max(0.0, cum - ah))
                            if nf > filled:
                                if t_first is None: t_first = rt
                                if src == "a": arch_f += nf - filled
                                else: from_api += nf - filled
                                filled = nf
                    c[f"filled_{lab}"] = round(filled, 4); c[f"tfirst_{lab}"] = t_first; c[f"api_{lab}"] = round(from_api, 4); c[f"arch_{lab}"] = round(arch_f, 4)
                c["ahead"] = ahead
            cells[(p, B)] = c
    res["cells"] = cells
    return res

def account(orders, B, p, lab, part_filter=None):
    """one account of 200 USD; orders = list of dicts with t0, end, closed, cost, shares, filled, won, alive (placed only). returns {idx: net} for orders taken."""
    take = {}
    locks = []   # (release_time, amount)
    for o in sorted(orders, key=lambda o: (o["t0"], o["q"], o["cid"])):
        locks = [(t, a) for t, a in locks if t > o["t0"]]
        free = CAP - sum(a for t, a in locks)
        if free + 1e-9 < B:
            take[o["i"]] = None; continue
        filled = o[f"filled_{lab}"]
        cost = filled * p / 10000
        payout = filled * (1.0 if o["won"] == 1 else 0.0)
        closed = o["closed"] if o["closed"] is not None else o["q"] + lib.SIX_H
        locks.append((o["end"], B - cost))
        locks.append((max(closed, o["end"]), cost))
        take[o["i"]] = payout - cost
    return take

def main():
    evs, summ, dropped = lib.load_events()
    tapes = load_tapes()
    fz_info = {}
    # ---------- data-API usability check on the validation markets
    plan = json.load(open(D + "tape_plan.json")) if os.path.exists(D + "tape_plan.json") else []
    valids = [c for c, k, b in plan if k == "validation"]
    evmap = {e["cid"]: e for e in evs}
    vt = vm = 0; vrows = []
    for cid in valids:
        t = tapes.get(cid); e = evmap[cid]
        if t is None or t.get("rows") is None: continue
        r = U.loc[cid]
        pr = e["prints"]
        n = k = 0
        for x in t["rows"]:
            tms = int(x["ts"]) * 1000
            if not (e["h0"] <= tms < e["h1"]): continue
            n += 1
            px = int(round(float(x["price"]) * 10000)); sz = float(x["size"])
            tok = 0 if x["token"] == r.tok0 else 1
            asset = 2 * e["m"] + tok; other = 2 * e["m"] + 1 - tok
            ok = False
            for j in range(pr.shape[1]):
                if abs(pr[1][j] - tms) > 2000 and abs(pr[0][j] - tms) > 2000: continue
                if abs(pr[5][j] - sz) > max(1e-6, 1e-3 * sz): continue
                if (int(pr[3][j]) == asset and int(pr[4][j]) == px) or (int(pr[3][j]) == other and int(pr[4][j]) == 10000 - px):
                    ok = True; break
            k += ok
        vrows.append(dict(cid=cid[:12], slug=e["slug"][:50], api_in_coverage=n, matched=k, archive_prints=int(pr.shape[1]), pages=t["pages"], complete=t["complete"]))
        vt += n; vm += k
    api_usable = bool(valids) and vt > 0 and vm / vt >= 0.90
    val_share = vm / vt if vt else None
    pd.DataFrame(vrows).to_csv(OUT + "api_match_check.csv", index=False)
    print("API match", vm, vt, val_share, "usable", api_usable, "validation markets with a tape", len(vrows), flush=True)
    # ---------- per event simulation
    rows = []
    for i, e in enumerate(evs):
        e["i"] = i
        t = tapes.get(e["cid"])
        sim = simulate(e, t, api_usable)
        e["sim"] = sim
        e["has_tape"] = bool(t is not None and t.get("rows") is not None)
        e["needs_tape"] = bool(sim["end"] > e["h1"])
    json.dump(dict(api_usable=api_usable, val_share=val_share, val_n=vt, val_matched=vm, val_markets=len(vrows)), open(OUT + "api_check.json", "w"))
    return evs, summ, dropped, api_usable, val_share

if __name__ == "__main__":
    evs, summ, dropped, api_usable, val_share = main()
    pickle.dump(dict(evs=evs, summ=summ, dropped=dropped, api_usable=api_usable, val_share=val_share), open(D + "final_state.pkl", "wb"))
    print(len(evs), "events", sum(e["alive"] for e in evs), "alive")
