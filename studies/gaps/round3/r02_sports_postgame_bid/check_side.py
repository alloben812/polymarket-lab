"""Taker-side convention check of the `side` field of last_trade_price rows on 50 prints (NOTES section 5). Draw: seed 7, 25 prints from Part S and 25 from Part F event markets
(prints of markets with an event, price level in the tracked zone, state known). For each print: state of the stored asset just before the print's receive time from the sequential
replay; token bid / ask; SELL should sit at <= best bid, BUY at >= best ask. Writes out/check_taker_side.csv"""
import sys, os, glob, gzip, pickle, random, csv
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import events as E, lib
import pandas as pd
D = E.D
random.seed(7)
U = E.universe()
rows_out = []
for part in ("S", "F"):
    files = sorted(glob.glob(D + f"ev/{part}_*.pkl.gz"))
    cands = []
    for f in files:
        d = pickle.load(gzip.open(f, "rb"))
        for e in d["events"]:
            pr = e["prints"]
            if pr.shape[1]:
                zone = ((pr[4] >= 9000) | (pr[4] <= 1000))
                for j in np.nonzero(zone)[0]:
                    cands.append((e["tag"], e["cid"], int(j)))
    random.shuffle(cands)
    picks = []
    bytag = {}
    for c in cands[:200]:
        bytag.setdefault(c[0], []).append(c)
    n = 0
    for tag, lst in sorted(bytag.items()):
        h0 = int(pd.Timestamp(tag.replace("T", " ") + ":00", tz="UTC").value // 10**6)
        # reload the hour once
        d = pickle.load(gzip.open(D + f"ev/{part}_{tag}.pkl.gz", "rb"))
        evm = {e["cid"]: e for e in d["events"]}
        if part == "S":
            e_raw = pickle.load(open(E.SDIR + f"add2/extract/{tag}/{tag}.cur.pkl", "rb"))
            mb = pd.read_parquet(E.SDIR + "markets_base.parquet", columns=["cid", "token0", "token1", "fam"])
            codes = {i: c for i, c in enumerate(mb.cid) if c in evm}
        else:
            e_raw = pickle.load(gzip.open(D + f"exF/{tag}.pkl.gz", "rb"))
            el = pd.read_csv(D + f"eligF/{tag}.csv"); codes = {i: c for i, c in enumerate(el.cid) if c in evm}
        hd = E.normalize(e_raw, codes, h0, part == "S")
        for (_, cid, j) in lst:
            if n >= 25: break
            e = evm[cid]; m = e["m"]
            pcg = E.group(hd.pc, 2, m); a = e["a_star"]
            pc_a = pcg[:, pcg[2].astype(np.int64) == a]
            if pc_a.shape[1]:
                oo = np.lexsort((pc_a[6], pc_a[0])); pc_a = pc_a[:, oo]
            snaps = sorted([b for b in hd.book if b[3] == a], key=lambda b: (b[0], b[2]))
            T, BB, AK, _, _ = E.timeline(hd, a, pc_a, snaps)
            pr = e["prints"]
            rt, ts, ro, asset, price, size, buy = pr[:, j]
            i = int(np.searchsorted(T, rt, side="left") - 1)
            if i < 0: continue
            bbA, akA = int(BB[i]), int(AK[i])
            if int(asset) == a:
                bid, ask = bbA, (akA if akA < 99999 else None)
            else:
                bid = 10000 - akA if akA <= 1000 else None
                ask = 10000 - bbA if bbA >= 9000 else None
            rows_out.append(dict(part=part, tag=tag, cid=cid[:12], rt=int(rt), side="BUY" if buy > 0.5 else "SELL", price=int(price), best_bid_before=bid, best_ask_before=ask,
                                 at_bid=int(bid is not None and price == bid), at_ask=int(ask is not None and price == ask),
                                 le_bid=int(bid is not None and price <= bid), ge_ask=int(ask is not None and price >= ask)))
            n += 1
        del hd, e_raw
        if n >= 25: break
with open("out/check_taker_side.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows_out[0])); w.writeheader(); w.writerows(rows_out)
import collections
c = collections.Counter()
for r in rows_out:
    c[(r["side"], "at_bid" if r["at_bid"] else "at_ask" if r["at_ask"] else "le_bid" if r["le_bid"] else "ge_ask" if r["ge_ask"] else "other")] += 1
print(len(rows_out), dict(c))
