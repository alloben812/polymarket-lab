"""Post-hoc attack on the protocol result (diagnostics, not new variants).
For the d5 and edgar timings at S = 50: list every market with a fill, where the fills sit relative to T_edgar and
T_react, the prices paid, the label, and how the price behaved. Writes out/attack.txt.
"""
from __future__ import annotations

import json
import statistics as st
import sys
from datetime import datetime, timezone
from pathlib import Path

import analyze as A

O = A.O


def fills_for(m_slug_rows, start, S, rate):
    offers = [x for x in m_slug_rows if x[3] == "offer" and start <= x[0] < start + 600 and x[1] <= A.CAP]
    cost = 0.0
    out = []
    for x in offers:
        room = S - cost
        if room <= 1e-9:
            break
        take = min(x[2], room / x[1])
        cost += take * x[1]
        out.append((x[0], x[1], take, x[4]))
    return out


def main():
    L = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    files = A.load_edgar()
    lines = []
    P = lines.append
    agg = {}
    for e in A.market_rows():
        m = e["markets"][0]
        prices = [float(x) for x in json.loads(m["outcomePrices"])]
        if max(prices) < 0.99:
            continue
        win = prices.index(max(prices))
        te = A.edgar_time(e["slug"].split("-")[0], m["endDate"], files)
        if te is None:
            continue
        rate = (m.get("feeSchedule") or {}).get("rate") or 0.0
        rows = json.load(open(A.D / "tapes" / f"{m['conditionId']}.json"))
        pr = []
        for r in rows:
            t = r["timestamp"] - A.LAG
            oi, side, p = r["outcome_index"], r["side"], float(r["price"])
            if oi == win and side == "BUY":
                q, k = p, "offer"
            elif oi != win and side == "SELL":
                q, k = 1 - p, "offer"
            elif oi == win and side == "SELL":
                q, k = p, "ws"
            else:
                q, k = 1 - p, "lb"
            pr.append((t, q, float(r["size"]), k, r["proxy_wallet"]))
        pr.sort()
        pre = [x for x in pr if x[0] < te - 1800]
        p_pre = pre[-1][1] if pre else None
        thr = min(0.95, (p_pre if p_pre is not None else 0.5) + 0.10)
        react = [x for x in pr if te - 1800 <= x[0] <= te + 1800 and x[1] >= thr]
        tr = react[0][0] if react else None
        t0 = min(te, tr) if tr is not None else te
        part = "early" if m["endDate"][:10] < A.SPLIT else "late"
        for name, start in (("d5", t0 + 5), ("edgar", te + L + 2)):
            f = fills_for(pr, start, 50, rate)
            if not f:
                continue
            net = sum(sh * (1 - q - A.fee(q, rate)) for _, q, sh, _ in f)
            cost = sum(sh * q for _, q, sh, _ in f)
            et = datetime.fromtimestamp(te, timezone.utc).strftime("%m-%d %H:%M:%S")
            rel_e = [round(t - te) for t, *_ in f]
            # prints in the 10 min before start (what the market was doing just before we start)
            prev = [round(x[1], 3) for x in pr if start - 600 <= x[0] < start]
            agg.setdefault((part, name), []).append({"slug": e["slug"], "net": net, "cost": cost,
                                                      "label": "gaap" if "-gaap-" in e["slug"] else "nongaap",
                                                      "first_fill_vs_edgar": rel_e[0], "minq": min(q for _, q, _, _ in f),
                                                      "pre_edgar": rel_e[0] < 0})
            P(f"{part} {name} {e['slug'][:55]:55s} edgar {et} p_pre {p_pre if p_pre is None else round(p_pre,3)} "
              f"react-edgar {None if tr is None else round(tr-te)} | fills vs edgar(s) {rel_e[:6]} q {[round(q,3) for _,q,_,_ in f][:6]} "
              f"cost {cost:.1f} net {net:.2f} | prev10min q {prev[-8:]}")
    P("")
    for (part, name), v in sorted(agg.items()):
        tot = sum(x["net"] for x in v)
        pre = [x for x in v if x["pre_edgar"]]
        P(f"{part} {name}: markets {len(v)}, net {tot:.1f}; first fill BEFORE T_edgar in {len(pre)} markets (net {sum(x['net'] for x in pre):.1f});"
          f" gaap {sum(x['net'] for x in v if x['label']=='gaap'):.1f} nongaap {sum(x['net'] for x in v if x['label']=='nongaap'):.1f};"
          f" net from fills with q<0.80 markets {sum(x['net'] for x in v if x['minq']<0.8):.1f}; top3 {sorted([round(x['net'],1) for x in v])[-3:]}")
    (O / "attack.txt").write_text("\n".join(lines))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
