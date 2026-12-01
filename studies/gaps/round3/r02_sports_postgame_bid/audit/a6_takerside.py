"""Own check of the taker-side convention of last_trade_price 'side' on the two Part F sample hours:
compare each print with the last best_bid_ask row of the same asset (venue ts strictly before the print)."""
import gzip, pickle, collections, numpy as np
D = "/home/user/polymarket-lab/data/r02_sports_postgame_bid/"
c = collections.Counter()
for tag in ("2026-10-06T15", "2026-11-12T05"):
    raw = pickle.load(gzip.open(D + f"exF/{tag}.pkl.gz", "rb"))
    lt = raw["ltp"]; bb = raw["bba"]
    ba = bb[2].astype(np.int64)
    idx = {}
    for a in np.unique(ba):
        s = np.nonzero(ba == a)[0]; s = s[np.argsort(bb[0][s], kind="stable")]; idx[a] = s
    for j in range(lt.shape[1]):
        a = int(lt[2, j]); ts = lt[0, j]; px = round(lt[3, j] * 10000); side = "BUY" if lt[5, j] > 0.5 else "SELL"
        if a not in idx: c["no_bba_asset"] += 1; continue
        s = idx[a]; k = np.searchsorted(bb[0][s], ts, side="left") - 1
        if k < 0: c["no_prior"] += 1; continue
        bid = round(bb[3, s[k]] * 10000); ask = round(bb[4, s[k]] * 10000)
        at = "bid" if px == bid else ("ask" if px == ask else ("below_bid" if px < bid else ("above_ask" if px > ask else "inside")))
        c[(side, at)] += 1
print(sorted(c.items(), key=lambda x: -x[1]))
