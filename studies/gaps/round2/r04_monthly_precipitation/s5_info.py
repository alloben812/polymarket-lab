"""Information line (hindsight, named so): quotes of every Seattle September bracket at the CLM decision time (10:54Z) and of the Seattle November brackets at their dead-times."""
import pickle, csv, datetime as dt
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
O = "/home/user/polymarket-lab/studies/gaps/round2/r04_monthly_precipitation/out/"
LEGS = list(csv.DictReader(open(D + "markets_extract.csv")))
def at(tag, t_iso, city, month):
    d = pickle.load(open(D + f"ex/{tag}.pkl", "rb"))
    t_ms = int(dt.datetime.fromisoformat(t_iso).timestamp() * 1000)
    rows = []
    for i, L in enumerate(LEGS):
        if L["city"] != city or L["month"] != month: continue
        best = None
        bba = d["bba"]
        for ts, lag, ac, bb, bk, ro in bba.T:
            if int(ac) // 2 == i and int(ac) % 2 == 0 and ts + lag <= t_ms:
                best = (bb, bk) if best is None or ts + lag >= best[2] else best
                best = (bb, bk, ts + lag) if (best is None or len(best) == 2 or ts + lag >= best[2]) else best
        op = d["open"].get(2 * i)
        rows.append(dict(bracket=L["title"], utc=t_iso, last_bba_bid=float(best[0]) if best else "", last_bba_ask=round(float(best[1]), 4) if best else "", opening_bid=op[2] if op else "", opening_ask=op[3] if op else ""))
    return rows
out = at("2026-10-01T10", "2026-10-01T10:54:00+00:00", "SEA", "september")
out += at("2026-11-27T02", "2026-11-27T02:27:00+00:00", "SEA", "november")
out += at("2026-11-26T21", "2026-11-26T21:58:00+00:00", "NYC", "november")
with open(O + "quotes_at_decision_hindsight.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=out[0].keys()); w.writeheader(); w.writerows(out)
for r in out: print(r)
