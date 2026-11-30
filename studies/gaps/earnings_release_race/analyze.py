"""Protocol run for family A (earnings EPS markets). See protocol.md.
Usage: python3 analyze.py [L_seconds]   (L = median EDGAR Atom latency measured live; default 10)
Writes out/markets.csv, out/variants.csv, out/report.txt.
"""
from __future__ import annotations

import csv
import json
import random
import statistics as st
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

D = Path("/home/user/polymarket-lab/data/gaps_earnings")
O = Path("/home/user/polymarket-lab/studies/gaps/earnings_release_race/out")
O.mkdir(exist_ok=True)
LAG = 3  # block time - 3 s = match time
CAP = 0.97
WIN = [1, 5, 30, 120, 600]
DELAYS = [1, 5, 30, 120]
SIZES = [20, 50, 200]
SPLIT = "2026-10-01"


def ts(s: str) -> float:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def fee(q: float, rate: float) -> float:
    return rate * q * (1 - q)


def load_edgar() -> dict[str, list[tuple[str, float]]]:
    tk = json.load(open(D / "edgar" / "company_tickers.json"))
    t2c = {v["ticker"].lower(): v["cik_str"] for v in tk.values()}
    out = {}
    for t, cik in t2c.items():
        f = D / "edgar" / f"CIK{cik:010d}.json"
        if not f.exists():
            continue
        out[t] = f
    return out


_sub_cache: dict = {}


def edgar_time(ticker: str, end_date: str, files: dict) -> float | None:
    f = files.get(ticker)
    if not f:
        return None
    if f not in _sub_cache:
        _sub_cache[f] = json.load(open(f))["filings"]["recent"]
    r = _sub_cache[f]
    e = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
    lo = (e - timedelta(days=3)).strftime("%Y-%m-%d")
    hi = (e + timedelta(days=45)).strftime("%Y-%m-%d")
    best = None
    for i in range(len(r["form"])):
        if r["form"][i] not in ("8-K", "8-K/A") or "2.02" not in (r["items"][i] or ""):
            continue
        if not (lo <= r["filingDate"][i] <= hi):
            continue
        t = ts(r["acceptanceDateTime"][i])
        if best is None or t < best:
            best = t
    return best


B_TICK = {"williams-sonoma": "wsm", "spotify": "spot", "analog-devices": "adi", "intuit": "intu", "dell": "dell",
          "take-two": "ttwo", "abbvie": "abbv", "att-t": "t", "apple": "aapl", "johnson-johnson": "jnj",
          "morgan-stanley": "ms", "sp-global": "spgi", "cisco": "csco", "booking": "bkng"}


def market_rows(family: str = "A"):
    """List of event-like dicts with exactly one market each and fields slug, endDate, markets, _ticker, _tapes."""
    if family == "A":
        ev = json.load(open(D / "events_closed.json"))
        ev = [e for e in ev if "2026-08-01" <= e["endDate"][:10] <= "2026-11-29" and e.get("markets")]
        for e in ev:
            e["_ticker"] = e["slug"].split("-")[0].lower()
            e["_tapes"] = "tapes"
        return ev
    import re
    out = []
    for e in json.load(open(D / "events_b.json")):
        mt = re.search(r"\(([A-Z]{1,5})\)", e.get("title", ""))
        tick = mt.group(1).lower() if mt else None
        if not tick:
            for k, v in B_TICK.items():
                if k in e["slug"]:
                    tick = v
                    break
        for m in e.get("markets") or []:
            if not m.get("closed"):
                continue
            out.append({"slug": m["slug"], "endDate": e["endDate"], "markets": [m], "_ticker": tick or "?",
                        "_tapes": "tapes_b"})
    return out


def analyse(L: float, rate_override: float | None = None, family: str = "A"):
    files = load_edgar()
    res = []
    excluded = defaultdict(int)
    for e in market_rows(family):
        m = e["markets"][0]
        slug = e["slug"]
        tick = e["_ticker"]
        prices = json.loads(m["outcomePrices"]) if isinstance(m["outcomePrices"], str) else m["outcomePrices"]
        prices = [float(x) for x in prices]
        if max(prices) < 0.99:
            excluded["not cleanly resolved"] += 1
            continue
        win = prices.index(max(prices))
        rate = (m.get("feeSchedule") or {}).get("rate") or 0.0
        if rate_override is not None:
            rate = rate_override
        label = "gaap" if "-gaap-eps" in slug else ("nongaap" if "nongaap-eps" in slug else ("operating" if family == "B" else "other"))
        rows = json.load(open(D / e["_tapes"] / f"{m['conditionId']}.json"))
        pr = []
        for r in rows:
            t = r["timestamp"] - LAG
            oi = r["outcome_index"]
            side = r["side"]
            p = float(r["price"])
            if oi == win and side == "BUY":
                q, kind = p, "offer"
            elif oi != win and side == "SELL":
                q, kind = 1 - p, "offer"
            elif oi == win and side == "SELL":
                q, kind = p, "winner_sold"
            else:
                q, kind = 1 - p, "loser_bought"
            pr.append((t, q, float(r["size"]), kind, r["proxy_wallet"], p))
        pr.sort(key=lambda x: x[0])
        te = edgar_time(tick, m["endDate"], files)
        part = "early" if m["endDate"][:10] < SPLIT else "late"
        rec = {"slug": slug, "label": label, "part": part, "rate": rate, "end": m["endDate"], "n_prints": len(pr),
               "t_edgar": te}
        if te is None:
            excluded["no 8-K Item 2.02 found"] += 1
            rec["status"] = "no_edgar"
            res.append(rec)
            continue
        pre = [x for x in pr if x[0] < te - 1800]
        p_pre = pre[-1][1] if pre else None
        rec["p_pre"] = p_pre
        thr = min(0.95, (p_pre if p_pre is not None else 0.5) + 0.10)
        react = [x for x in pr if te - 1800 <= x[0] <= te + 1800 and x[1] >= thr]
        tr = react[0][0] if react else None
        t0 = min(te, tr) if tr is not None else te
        rec.update({"t_react": tr, "t0": t0, "react_minus_edgar": (tr - te) if tr is not None else None})
        reflect = [x for x in pr if x[0] >= t0 and x[1] >= 0.95]
        rec["t_reflect_after_t0"] = (reflect[0][0] - t0) if reflect else None
        after = [x for x in pr if x[0] >= t0]
        # winner-eq price 10 min after t0: last print at or before t0+600
        upto = [x for x in pr if x[0] <= t0 + 600]
        rec["q_10min"] = upto[-1][1] if upto else None
        rec["uncertain"] = p_pre is not None and p_pre < 0.90
        stale = [x for x in after if x[3] == "offer" and x[1] < 0.95]
        for w in WIN:
            s = [x for x in stale if x[0] < t0 + w]
            rec[f"stale_usd_{w}"] = sum(x[2] * x[1] for x in s)
            rec[f"stale_gross_{w}"] = sum(x[2] * (1 - x[1]) for x in s)
            rec[f"stale_net_{w}"] = sum(x[2] * (1 - x[1] - fee(x[1], rate)) for x in s)
        s10 = [x for x in stale if x[0] < t0 + 600]
        byw = defaultdict(float)
        for x in s10:
            byw[x[4]] += x[2] * (1 - x[1] - fee(x[1], rate))
        rec["wallets_10m"] = len(byw)
        rec["wallet_profit"] = dict(byw)
        rec["wrong_side_takers_usd_10m"] = sum(x[2] * x[5] for x in after if x[0] < t0 + 600 and x[3] != "offer")
        # prepared order simulation
        timings = {f"d{d}": t0 + d for d in DELAYS}
        timings["edgar"] = te + L + 2
        for name, start in timings.items():
            offers = [x for x in pr if x[3] == "offer" and start <= x[0] < start + 600 and x[1] <= CAP]
            for S in SIZES:
                cost = 0.0
                sh = 0.0
                fees = 0.0
                for x in offers:
                    room = S - cost
                    if room <= 1e-9:
                        break
                    take = min(x[2], room / x[1])
                    cost += take * x[1]
                    sh += take
                    fees += take * fee(x[1], rate)
                rec[f"sim_{name}_{S}_net"] = sh - cost - fees
                rec[f"sim_{name}_{S}_cost"] = cost
        rec["status"] = "ok"
        res.append(rec)
    return res, excluded


def boot_ci(vals, n=4000, seed=7):
    if not vals:
        return (0.0, 0.0)
    rnd = random.Random(seed)
    k = len(vals)
    sums = sorted(sum(vals[rnd.randrange(k)] for _ in range(k)) for _ in range(n))
    return sums[int(0.025 * n)], sums[int(0.975 * n) - 1]


def mean_se(v):
    if len(v) < 2:
        return (v[0] if v else 0.0, float("nan"))
    return st.mean(v), st.stdev(v) / len(v) ** 0.5


def days_in(part):
    return 61 if part == "early" else 60  # Aug 1-Sep 30 = 61; Oct 1-Nov 29 = 60


def report(res, excluded, L, tag=""):
    lines = []
    P = lines.append
    ok = [r for r in res if r["status"] == "ok"]
    P(f"=== {tag} L={L}")
    P(f"markets total {len(res)}, with T_edgar {len(ok)}; excluded: {dict(excluded)}")
    for part in ("early", "late", "all"):
        rr = [r for r in ok if part == "all" or r["part"] == part]
        P(f"\n--- part {part}: {len(rr)} markets ({sum(r['uncertain'] for r in rr)} uncertain before, p_pre<0.90)")
        rl = [r["react_minus_edgar"] for r in rr if r["react_minus_edgar"] is not None]
        if rl:
            rl.sort()
            P(f"T_react - T_edgar: n={len(rl)} median {st.median(rl):.0f}s p10 {rl[int(.1*len(rl))]:.0f} p90 {rl[int(.9*len(rl))]:.0f};"
              f" share before EDGAR {sum(x < 0 for x in rl)/len(rl):.2f}; no reaction print {len(rr)-len(rl)}")
        tf = sorted(r["t_reflect_after_t0"] for r in rr if r["t_reflect_after_t0"] is not None and r["uncertain"])
        if tf:
            P(f"uncertain markets: T0 -> first q>=0.95: n={len(tf)} median {st.median(tf):.0f}s, within 30s {sum(x<=30 for x in tf)}, within 120s {sum(x<=120 for x in tf)}, within 600s {sum(x<=600 for x in tf)}")
        for w in WIN:
            usd = sum(r[f"stale_usd_{w}"] for r in rr)
            g = sum(r[f"stale_gross_{w}"] for r in rr)
            n = [r[f"stale_net_{w}"] for r in rr]
            lo, hi = boot_ci(n)
            P(f"stale prints within T0+{w}s: traded ${usd:,.0f}, taker profit gross ${g:,.0f}, net ${sum(n):,.0f} [CI {lo:,.0f}..{hi:,.0f}], markets with any {sum(1 for r in rr if r[f'stale_usd_{w}']>0)}")
        wp = defaultdict(float)
        for r in rr:
            for k, v in r["wallet_profit"].items():
                wp[k] += v
        tot = sum(wp.values())
        top = sorted(wp.values(), reverse=True)[:3]
        P(f"wallets taking stale offers within 10 min: {len(wp)}; top-3 share of net {sum(top)/tot if tot else 0:.2f}; top3 ${[round(x) for x in top]}")
        P(f"median per-market distinct wallets (markets with any): {st.median([r['wallets_10m'] for r in rr if r['wallets_10m']] or [0])}")
        for lab in ("gaap", "nongaap", "other", "operating"):
            q = [r for r in rr if r["label"] == lab and r["q_10min"] is not None]
            if q:
                P(f"  {lab}: markets {len(q)}, q(T0+10min)<0.50 in {sum(r['q_10min']<0.5 for r in q)} ({sum(r['q_10min']<0.5 for r in q)/len(q):.1%}); <0.90 in {sum(r['q_10min']<0.9 for r in q)}")
        P("variant | markets with fill | mean net/market | se | t | sum net | boot CI | net/day | cost sum | mean net per filled market | sum w/o top3")
        for name in [f"d{d}" for d in DELAYS] + ["edgar"]:
            for S in SIZES:
                v = [r[f"sim_{name}_{S}_net"] for r in rr]
                c = [r[f"sim_{name}_{S}_cost"] for r in rr]
                nf = sum(1 for x in c if x > 0)
                m, se = mean_se(v)
                lo, hi = boot_ci(v)
                wo = sum(sorted(v)[:-3]) if len(v) > 3 else 0
                d = days_in(part) if part != "all" else 121
                P(f"{name} S={S} | {nf} | {m:.3f} | {se:.3f} | {m/se if se and se==se and se>0 else float('nan'):.2f} | {sum(v):.2f} | {lo:.2f}..{hi:.2f} | {sum(v)/d:.2f} | {sum(c):.0f} | {(sum(v)/nf if nf else 0):.2f} | {wo:.2f}")
    return lines


def main():
    L = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    res, exc = analyse(L)
    lines = report(res, exc, L, "current fee rate")
    res4, exc4 = analyse(L, rate_override=0.04)
    lines += ["", ""] + report(res4, exc4, L, "sensitivity: fee rate 0.04")
    (O / "report.txt").write_text("\n".join(lines))
    keys = [k for k in res[0].keys() if k != "wallet_profit"]
    allk = []
    for r in res:
        for k in r:
            if k != "wallet_profit" and k not in allk:
                allk.append(k)
    with open(O / "markets.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=allk)
        w.writeheader()
        for r in res:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items() if k != "wallet_profit"})
    json.dump([{k: v for k, v in r.items()} for r in res], open(D / "markets_full.json", "w"))
    # family B (descriptive only)
    resb, excb = analyse(L, family="B")
    linesb = report(resb, excb, L, "FAMILY B (operating numbers, descriptive only), current fee rate")
    (O / "report_familyB.txt").write_text("\n".join(linesb))
    print("\n".join(lines))
    print("\n".join(linesb))


if __name__ == "__main__":
    main()
