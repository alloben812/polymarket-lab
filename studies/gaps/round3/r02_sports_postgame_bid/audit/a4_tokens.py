"""How many book rows the non-stored token has, on the two Part F sample hours; and whether its own bids agree with 1 - asks of the stored token."""
import gzip, pickle, collections, numpy as np, pandas as pd
D = "/home/user/polymarket-lab/data/r02_sports_postgame_bid/"
for tag in ("2026-10-06T15", "2026-11-12T05"):
    raw = pickle.load(gzip.open(D + f"exF/{tag}.pkl.gz", "rb")); pca = raw["pc"][2].astype(np.int64)
    el = pd.read_csv(D + f"eligF/{tag}.csv")
    c = collections.Counter(pca.tolist()); nb = collections.Counter(b[3] for b in raw["book"])
    ratios = []
    for m in range(len(el)):
        x = sorted([c[2*m] + nb[2*m], c[2*m+1] + nb[2*m+1]])
        if x[0]: ratios.append((x[0], x[1]))
    print(tag, "markets with both tokens", len(ratios), "minor/major rows", ratios[:15])
    # compare snapshots of the two tokens at nearly the same time
    by = collections.defaultdict(list)
    for b in raw["book"]: by[b[3]].append(b)
    agree = dis = 0
    for m in range(len(el)):
        A, B = by[2*m], by[2*m+1]
        for b in B[:20]:
            near = [a for a in A if abs(a[0] - b[0]) <= 0]
            if near:
                a = near[0]; bbB = max(b[4]) if b[4] else None; akA = min(a[5]) if a[5] else None
                if bbB is not None and akA is not None:
                    if abs(bbB - (1 - akA)) < 1e-9: agree += 1
                    else: dis += 1
    print(tag, "same-ts snapshots: B best bid == 1 - A best ask:", agree, "differ:", dis)
