"""R3-03 engine: prints, modal bucket, placement checks, entries, capital, outcomes (NOTES_IMPL.md)."""
import csv, gzip, json, collections, os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lib import *

PRINT_LAG, PRINT_BACK = 1800, 10800
STAKE, ACCOUNT = 10.0, 200.0
FAMS_MAIN = ("economics", "counters")


def print_at(points, T):
    best = None
    for t, p in points:
        if T - PRINT_BACK <= t <= T - PRINT_LAG and (best is None or t > best[0]):
            best = (t, p)
    return None if best is None else best[1]


def bkey(x, parse_ok):
    try:
        thr = float(x["thr"])
    except (TypeError, ValueError):
        thr = 1e9
    if parse_ok:
        return (x["key"][0], x["key"][1], thr, x["slug"])
    return (1, thr, 0.0, x["slug"])


class Ctx:
    def __init__(self):
        self.allr = list(csv.DictReader(open(HERE / "ladders.csv")))
        self.lad = [r for r in self.allr if r["status"] == "ladder"]
        self.mk = collections.defaultdict(list)
        for m in csv.DictReader(open(HERE / "markets.csv")):
            self.mk[m["event"]].append(m)
        self.pts = collections.defaultdict(dict)
        p = DATA / "ph" / "points.jsonl"
        if p.exists():
            for line in open(p):
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                self.pts[(d["event"], d["P"])][d["tok"]] = d["pts"]
        self._st = {}
        self._tape = {}
        self._ev = {}

    def ladders(self, period, group):
        fams = FAMS_MAIN if group == "main" else ("weather-temp",)
        return sorted([r for r in self.lad if r["period"] == period and r["family"] in fams], key=lambda r: (int(r["P"]), r["event"]))

    def state(self, r, H):
        key = (r["event"], H)
        if key in self._st:
            return self._st[key]
        P = int(r["P"]); T = P - H * 3600
        toks = self.pts.get((r["event"], P), {})
        st = {"event": r["event"], "T": T, "P": P, "H": H,
              "hist_missing": sum(1 for m in self.mk[r["event"]] if toks.get(m["yes_token"])) < 3}
        b = []
        for m in self.mk[r["event"]]:
            pr = print_at(toks.get(m["yes_token"], []), T)
            if pr is not None:
                b.append({"cid": m["cid"], "title": m["title"], "tok": m["yes_token"], "yi": int(m["yes_index"]), "print": pr,
                          "key": None if m["cls"] == "" else (int(m["cls"]), float(m["num"])), "thr": m["thr"], "slug": m["slug"]})
        st["n"] = len(b)
        st["parse_ok"] = all(x["key"] is not None for x in b)
        b.sort(key=lambda x: bkey(x, st["parse_ok"]))
        st["buckets"] = b
        if b:
            mx = max(x["print"] for x in b)
            mi = next(i for i, x in enumerate(b) if x["print"] == mx)
            st["modal"] = b[mi]
            st["nb"] = [b[i] for i in (mi - 1, mi + 1) if 0 <= i < len(b)]
        self._st[key] = st
        return st

    # ---- tapes
    def tape(self, cid):
        if cid in self._tape:
            return self._tape[cid]
        p = DATA / "tapes" / f"{cid}.json.gz"
        v = None
        if p.exists():
            with gzip.open(p, "rt") as f:
                v = json.load(f)
        self._tape[cid] = v
        return v

    def live(self, cid, T):
        """True / False / None (not computable)."""
        tp = self.tape(cid)
        if tp is None:
            return None
        lo = T - 6 * 3600
        if not (tp["complete"] or tp["oldest"] <= lo):
            return None
        return any(lo <= t <= T for t, _, _ in tp["rows"])

    def tape_price(self, cid, T):
        tp = self.tape(cid)
        if tp is None:
            return None, "na"
        lo = T - 3 * 3600
        if not (tp["complete"] or tp["oldest"] <= lo):
            return None, "na"
        c = [(t, p) for t, p, _ in tp["rows"] if lo <= t <= T]
        if not c:
            return None, "none"
        return max(c)[1], "ok"

    # ---- event outcome info (closedTime used for release; outcomePrices only in outcome step)
    def event(self, slug):
        if slug not in self._ev:
            self._ev[slug] = {m["conditionId"]: m for m in load_event(slug).get("markets", [])}
        return self._ev[slug]


def decide(ctx, r, vi, live_on=True, tape_entry=False, rate=0.01, c=0.01):
    H, leg, band = VARIANTS[vi]
    st = ctx.state(r, H)
    row = {"event": r["event"], "family": r["family"], "period": r["period"], "vi": vi, "H": H, "leg": leg, "T": st["T"], "P": st["P"],
           "n_at_T": st["n"], "hist_missing": int(st["hist_missing"]), "modal_title": "", "modal_print": "", "modal_cid": "", "status": "", "legs": []}
    if st["n"] < 3:
        row["status"] = "n_lt3"; return row
    m = st["modal"]
    row["modal_title"], row["modal_print"], row["modal_cid"] = m["title"], m["print"], m["cid"]
    if not (band[0] <= m["print"] <= band[1]):
        row["status"] = "out_of_band"; return row
    if live_on:
        lv = ctx.live(m["cid"], st["T"])
        if lv is None:
            row["status"] = "liveness_na"; return row
        if not lv:
            row["status"] = "not_live"; return row
    if leg == "A":
        targets = [(m, "No", 1.0 - m["print"], STAKE)]
    else:
        if not st["parse_ok"]:
            row["status"] = "legB_unparsed"; return row
        nb = st["nb"]
        if not nb:
            row["status"] = "no_neighbour"; return row
        per = STAKE / len(nb)
        targets = [(x, "Yes", x["print"], per) for x in nb]
    legs = []
    for x, side, base, stake in targets:
        if tape_entry:
            tp, s = ctx.tape_price(x["cid"], st["T"])
            if s != "ok":
                row["status"] = "tape_" + s; return row
            base = (1.0 - tp) if side == "No" else tp
        cost = base + c
        fee = fee_per_share(cost, rate)
        legs.append({"cid": x["cid"], "title": x["title"], "side": side, "yi": x["yi"], "print": x["print"], "base": base, "cost": cost, "fee": fee,
                     "shares": stake / (cost + fee), "stake": stake})
    row["legs"] = legs
    row["status"] = "candidate"
    return row


def capital(ctx, rows):
    """Order by (T, event); release at the bought market's closedTime (P + 48 h if missing or earlier than T)."""
    openl = []
    for row in sorted([x for x in rows if x["status"] == "candidate"], key=lambda x: (x["T"], x["event"])):
        T = row["T"]
        openl = [(rel, s) for rel, s in openl if rel > T]
        committed = sum(s for _, s in openl)
        if ACCOUNT - committed >= STAKE - 1e-9:
            row["status"] = "placed"
            ev = ctx.event(row["event"])
            for lg in row["legs"]:
                ct = ts(ev[lg["cid"]].get("closedTime"))
                lg["closed_before_T"] = int(ct is not None and ct < T)
                rel = ct if (ct is not None and ct >= T) else row["P"] + 48 * 3600
                openl.append((rel, lg["stake"]))
        else:
            row["status"] = "capital"
    return rows


def outcomes(ctx, rows):
    for row in rows:
        if row["status"] != "placed":
            continue
        ev = ctx.event(row["event"])
        net, ok = 0.0, True
        for lg in row["legs"]:
            m = ev[lg["cid"]]
            try:
                op = [float(x) for x in jl(m.get("outcomePrices"))]
                oc = jl(m.get("outcomes"))
                assert len(op) == 2 and abs(sum(op) - 1) < 0.02 and all(0 <= x <= 1 for x in op)
                pay = op[oc.index(lg["side"])]
            except Exception:
                ok = False
                lg["payout"] = ""
                continue
            lg["payout"] = pay
            lg["net"] = lg["shares"] * (pay - lg["cost"] - lg["fee"])
            net += lg["net"]
        row["net"] = net if ok else None
        if not ok:
            row["status"] = "unsettled"
    return rows
