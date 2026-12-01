"""R3-01 receive-clock replay of the stored token: lead1 compute.py `Book` (NOTES_IMPL item 3) with the extract passed in
and an incremental state cache that gives exactly the same states as the full rebuild (used for many query times)."""
import numpy as np


class Book:
    def __init__(self, E, a):
        o = E["open"].get(a)
        self.open = (dict(o[0]), dict(o[1])) if o else ({}, {})
        bk = E["book"]
        b = bk[bk.a == a].sort_values(["ts", "ro"]) if len(bk) else bk
        if len(b):
            self.s_ts = b.ts.to_numpy(np.int64); self.s_rt = (b.ts + b.lag).to_numpy(np.int64)
            self.s_bids = list(b.bids); self.s_asks = list(b.asks)
        else:
            self.s_ts = np.zeros(0, np.int64); self.s_rt = np.zeros(0, np.int64); self.s_bids = []; self.s_asks = []
        pc = E["pc"]
        c = pc[pc.a == a].sort_values(["ts", "ro"]) if len(pc) else pc
        n = len(c)
        self.c_ts = c.ts.to_numpy(np.int64) if n else np.zeros(0, np.int64)
        self.c_rt = (c.ts + c.lag).to_numpy(np.int64) if n else np.zeros(0, np.int64)
        self.c_p = np.round(c.p.to_numpy(float), 4) if n else np.zeros(0)
        self.c_z = c.z.to_numpy(float) if n else np.zeros(0)
        self.c_b = (c.side.to_numpy() == "BUY") if n else np.zeros(0, bool)
        self.c_sufmin = np.minimum.accumulate(self.c_rt[::-1])[::-1] if n else np.zeros(0, np.int64)
        ba = E["bba"]
        r = ba[ba.a == a].sort_values(["ts", "ro"]) if len(ba) else ba
        self.r_rt = (r.ts + r.lag).to_numpy(np.int64) if len(r) else np.zeros(0, np.int64)
        self.r_bb = r.bb.to_numpy(float) if len(r) else np.zeros(0)
        self.r_bk = r.bk.to_numpy(float) if len(r) else np.zeros(0)
        self._cache = None  # (snapshot index, set of applied change indices as sorted array, max ts applied, bids, asks)

    def at(self, q):
        """Full rebuild (lead1)."""
        el = np.nonzero(self.s_rt <= q)[0]
        if len(el):
            i = el[-1]
            sts = self.s_ts[i]; bids = dict(self.s_bids[i]); asks = dict(self.s_asks[i])
        else:
            i = -1; sts = -(1 << 60); bids, asks = dict(self.open[0]), dict(self.open[1])
        lo = int(np.searchsorted(self.c_ts, sts, side="left"))
        hi = int(np.searchsorted(self.c_sufmin, q, side="right"))
        idx = np.zeros(0, np.int64)
        if hi > lo:
            idx = np.arange(lo, hi)[self.c_rt[lo:hi] <= q]
            for p, z, b in zip(self.c_p[idx], self.c_z[idx], self.c_b[idx]):
                d = bids if b else asks
                if z > 0:
                    d[p] = z
                else:
                    d.pop(p, None)
        return bids, asks

    def at_inc(self, q):
        """Same state as at(q); reuses the previous state when the snapshot is the same and every newly eligible change
        has a venue timestamp (and ordinal position) after all already applied ones. Returns (bids, asks) as copies."""
        el = np.nonzero(self.s_rt <= q)[0]
        i = int(el[-1]) if len(el) else -1
        sts = self.s_ts[i] if i >= 0 else -(1 << 60)
        lo = int(np.searchsorted(self.c_ts, sts, side="left"))
        hi = int(np.searchsorted(self.c_sufmin, q, side="right"))
        idx = np.arange(lo, hi)[self.c_rt[lo:hi] <= q] if hi > lo else np.zeros(0, np.int64)
        ch = self._cache
        if ch is not None and ch[0] == i and q >= ch[5] and len(idx) >= len(ch[1]) and (
                len(ch[1]) == 0 or np.array_equal(idx[:len(ch[1])], ch[1])):
            applied = len(ch[1]); bids, asks = ch[3], ch[4]
        else:
            applied = 0
            if i >= 0:
                bids = dict(self.s_bids[i]); asks = dict(self.s_asks[i])
            else:
                bids, asks = dict(self.open[0]), dict(self.open[1])
        for k in idx[applied:]:
            d = bids if self.c_b[k] else asks
            if self.c_z[k] > 0:
                d[self.c_p[k]] = self.c_z[k]
            else:
                d.pop(self.c_p[k], None)
        self._cache = (i, idx, None, bids, asks, q)
        return dict(bids), dict(asks)

    def recorded(self, q):
        el = np.nonzero(self.r_rt <= q)[0]
        if not len(el):
            return None
        i = el[-1]
        return self.r_bb[i], self.r_bk[i]
