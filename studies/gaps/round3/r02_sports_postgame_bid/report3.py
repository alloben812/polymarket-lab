"""Information tables (not part of the verdict): API-vs-archive match detail, API-tape reading of the taken orders, event-rule variants.
usage: python3 -I report3.py [variants] -> out/info_generated.md"""
import sys, os, json, math, collections, pickle, glob
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib, sim2, report2
from sim2 import PS, U
OUT = HERE + "/out/"
D = lib.D
L = []
evs = report2.evs
# ------------------------------------------------ 1. match detail on the 20 validation markets
val = sim2.validation_set(evs)
cat = collections.Counter()
rows = []
for e in val:
    t = sim2.get_tape(e["cid"]); r = U.loc[e["cid"]]; pr = e["prints"]
    n = k = nosz = noprint = 0
    for x in t["rows"]:
        tms = int(x["ts"]) * 1000
        if not (e["h0"] <= tms <= e["h1"]): continue
        n += 1
        px = int(round(float(x["price"]) * 10000)); sz = float(x["size"])
        tok = 0 if x["token"] == r.tok0 else 1
        asset = 2 * e["m"] + tok; other = 2 * e["m"] + 1 - tok
        near = [j for j in range(pr.shape[1]) if abs(pr[1][j] - tms) <= 2000]
        ok = any(abs(pr[5][j] - sz) <= max(1e-6, 1e-3 * sz) and ((int(pr[3][j]) == asset and int(pr[4][j]) == px) or (int(pr[3][j]) == other and int(pr[4][j]) == 10000 - px)) for j in near)
        if ok: k += 1
        elif not near: noprint += 1
        else: nosz += 1
    rows.append((e["part"], e["fam"], e["cid"][:12], n, k, noprint, nosz, int(pr.shape[1])))
L.append("### Data-API match check, 20 validation markets (rule: used only if >= 90% of API trades inside the coverage match)\n")
L.append("| part | family | market | API trades in the coverage hour | matched | no archive print within 2 s | print near but size/price differ | archive prints in the hour |\n|---|---|---|---|---|---|---|---|")
for r in rows: L.append("| " + " | ".join(str(x) for x in r) + " |")
tn = sum(r[3] for r in rows); tk = sum(r[4] for r in rows)
L.append(f"\nTotal: {tk} of {tn} matched = {tk/tn:.4f}; with the side field compared as well: {sim2.match_check(evs)[3]}. Per market share (median): {np.median([r[4]/r[3] for r in rows if r[3]]):.3f}; markets with share >= 0.9: {sum(1 for r in rows if r[3] and r[4]/r[3] >= 0.9)} of {sum(1 for r in rows if r[3])}.\n")

# ------------------------------------------------ 2. API-tape reading of the taken orders (B = 50), same orders as the base account
N = report2.analyse(evs, "base")
import hashlib
have = {os.path.basename(f)[:-5] for f in glob.glob(D + "tapes_info/*.json")}
L.append("### API-tape reading of the orders the 50 USD account takes (information only; same orders, same ahead, eligible trades = API trades with block time in (t0, min(order end, coverage end)])\n")
L.append("| level | taken orders | with an API tape (reached the hour start) | fills archive prints: orders with a fill / filled USD | fills API trades: orders with a fill / filled USD | net USD scaled, archive | net USD scaled, API (taken orders with a tape; others archive) |\n|---|---|---|---|---|---|---|")
for p in PS:
    c = N["cells"][(p, 50)]
    nt = nta = 0; fa_n = fb_n = 0; fa_usd = fb_usd = 0.0; neta = netb = 0.0
    for (o, t, f, net) in c["res_q"]:
        if not t: continue
        e, s = o["e"], o["sim"]; nt += 1
        sc = report2.SC[e["part"]]
        sh, fq, fa, fp = sim2.fills(e, s, p, 50, "q")
        neta += net * sc
        tp = D + f"tapes_info/{e['cid']}.json"
        fb = fq
        if os.path.exists(tp):
            T = json.load(open(tp))
            if T.get("rows") is not None and T.get("reached"):
                nta += 1
                r = U.loc[e["cid"]]
                tside = r.tok0 if e["side_token"] == 0 else r.tok1; tother = r.tok1 if e["side_token"] == 0 else r.tok0
                items = []
                for k, x in enumerate(T["rows"]):
                    tms = int(x["ts"]) * 1000
                    if tms <= e["t0"] or tms > min(s["end"], e["h1"]): continue
                    px = int(round(float(x["price"]) * 10000))
                    if x["token"] == tside and x["side"] == "SELL": items.append((tms, tms, k, float(x["size"]), 1, px))
                    elif x["token"] == tother and x["side"] == "BUY": items.append((tms, tms, k, float(x["size"]), 0, 10000 - px))
                items.sort(); items, _ = sim2.dedupe_pairs(items)
                cum = sum(it[3] for it in items if it[5] <= p)
                fb = min(sh, max(0.0, cum - s["cells"][p]["ahead"]))
        fa_n += fq > 0; fb_n += fb > 0; fa_usd += fq * p / 1e4; fb_usd += fb * p / 1e4
        won = e["won"] == 1
        netb += ((fb if won else 0.0) - fb * p / 1e4) * sc
    L.append(f"| {p/10000:.3f} | {nt} | {nta} | {fa_n} / {fa_usd:.2f} | {fb_n} / {fb_usd:.2f} | {neta:.3f} | {netb:.3f} |")
L.append("")

# ------------------------------------------------ 2b. capital not binding (information)
L.append("### Capital not binding (information only): every placed order of every alive event funded separately, same fills (archive prints, queue rule)\n")
L.append("| level | B | placed orders | orders with a fill | filled USD | net USD unscaled (S / F) | D3-equivalent USD/day | halves (by q) |\n|---|---|---|---|---|---|---|---|")
for B in (50, 200):
    for p in PS:
        c = N["cells"][(p, B)]
        nS = nF = 0.0; nf = 0; fu = 0.0; hh = [0.0, 0.0]
        for o in c["ords"]:
            e = o["e"]; sh, f, fa, fp = sim2.fills(e, o["sim"], p, B, "q")
            nt = (f if e["won"] == 1 else 0.0) - f * p / 1e4
            if e["part"] == "S": nS += nt
            else: nF += nt
            nf += f > 0; fu += f * p / 1e4
            hh[N["half_of"][e["cid"]]] += nt * report2.SC[e["part"]]
        L.append(f"| {p/10000:.3f} | {B} | {len(c['ords'])} | {nf} | {fu:.2f} | {nS:.3f} / {nF:.3f} | {nS*report2.SC['S']+nF*report2.SC['F']:.3f} | {hh[0]:.3f} / {hh[1]:.3f} |")
L.append("")

# ------------------------------------------------ 2c. account on all events, alive or not (information)
evs_all = [dict(e, alive=True) for e in evs]
M = report2.analyse(evs_all, "all")
L.append("### Account on all events including the not-alive ones (information only), 50 USD\n")
L.append("| events used | " + " | ".join(f"D3 {p/10000:.3f}" for p in PS) + " |\n|---|---|---|---|---|")
L.append(f"| all {M['events']} events | " + " | ".join(f"{M['cells'][(p, 50)]['D3_q']:.3f}" for p in PS) + " |")
L.append(f"| alive only {N['alive']} (deciding) | " + " | ".join(f"{N['cells'][(p, 50)]['D3_q']:.3f}" for p in PS) + " |\n")
del M, evs_all

# ------------------------------------------------ 3. variants
if "variants" in sys.argv:
    L.append("### Information variants of the event rule (stage 1 re-run; order end at the coverage end, archive prints; 50 USD account)\n")
    L.append("| variant | events | alive | wrong readings (alive) / rate | D3 0.990 | D3 0.995 | D3 0.997 | D3 0.999 |\n|---|---|---|---|---|---|---|---|")
    for name in ("ev", "ev_hold120", "ev_hold900", "ev_thr970", "ev_thr990"):
        os.environ["R02_EVDIR"] = name
        if len(glob.glob(D + name + "/*.pkl.gz")) < 125:
            L.append(f"| {name} | incomplete ({len(glob.glob(D + name + '/*.pkl.gz'))} of 125 hour files) | | | | | | |"); continue
        ev2, s2, d2 = lib.load_events()
        ev2.sort(key=lambda e: (e["q"], e["cid"]))
        M = report2.analyse(ev2, name)
        lab = {"ev": "base: hold 300 s, 0.980", "ev_hold120": "hold 120 s, 0.980", "ev_hold900": "hold 900 s, 0.980", "ev_thr970": "hold 300 s, 0.970", "ev_thr990": "hold 300 s, 0.990"}[name]
        L.append(f"| {lab} | {M['events']} | {M['alive']} | {M['d2_market_k']} of {M['d2_market_n']} = {M['d2_market']*100:.3f}% | " + " | ".join(f"{M['cells'][(p, 50)]['D3_q']:.3f}" for p in PS) + " |")
        del ev2, M
    L.append("")
open(OUT + "info_generated.md", "w").write("\n".join(L))
print("\n".join(L))
