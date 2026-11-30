"""S2 market table (protocol section 2) and tape download. Output: data/gaps_macro_nonus/markets_s2.json, tapes/."""
import gzip, json, os, sys, time, calendar
from pmlab import dataapi

D = "/home/user/polymarket-lab/data/gaps_macro_nonus"
os.makedirs(f"{D}/tapes", exist_ok=True)


def utc(s):
    return calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M"))


# (release id, series, class, T or None, event slug)
EV = [
    ("BANXICO-aug", "Banxico", "F", "2026-08-06 19:00", "bank-of-mexico-decision-in-august"),
    ("RBA-aug", "RBA", "F", "2026-08-11 04:30", "reserve-bank-of-australia-decision-in-august"),
    ("UK-GDP-q2", "UK GDP", "F", "2026-08-12 06:00", "uk-gdp-growth-in-q2-2026-qoq"),
    ("AR-CPI-jul", "Argentina CPI", "F", "2026-08-13 19:00", "argentina-monthly-inflation-july-20260714204403042"),
    ("JP-GDP-q2", "Japan GDP", "F", "2026-08-16 23:50", "japan-gdp-growth-in-q2-2026-qoq-annualized"),
    ("CA-GDP-jun", "Canada GDP", "F", "2026-08-28 12:30", "canada-gdp-june-2026-mom"),
    ("BOI-aug", "Bank of Israel", "F", "2026-08-31 13:00", "bank-of-israel-decision-in-august"),
    ("BCB-aug", "Bank of Brazil", "N", None, "bank-of-brazil-decision-in-august"),
    ("BCB-sep", "Bank of Brazil", "N", None, "bank-of-brazil-decision-in-september-20260616232552895"),
    ("BCB-nov", "Bank of Brazil", "N", None, "bank-of-brazil-decision-in-november-1785878499354"),
    ("RBI-aug", "RBI", "N", None, "reserve-bank-of-india-decision-in-august-20260630194149522"),
    ("RBI-oct", "RBI", "N", None, "reserve-bank-of-india-decision-in-october-20260908161500001"),
    ("BOK-aug", "Bank of Korea", "N", None, "bank-of-korea-decision-in-august"),
    ("BOK-oct", "Bank of Korea", "N", None, "bank-of-korea-decision-in-october"),
    ("BOK-nov", "Bank of Korea", "N", None, "bank-of-korea-decision-in-november"),
    ("BOJ-sep", "Bank of Japan", "N", None, "bank-of-japan-decision-in-september-20260616002734979"),
    ("BOJ-oct", "Bank of Japan", "N", None, "bank-of-japan-decision-in-october-20260731151537"),
    ("SARB-sep", "SARB", "N", None, "south-african-reserve-bank-decision-in-september-20260723230203732"),
    ("SARB-nov", "SARB", "N", None, "south-african-reserve-bank-decision-in-november-2026"),
    ("COL-sep", "Colombia CB", "N", None, "central-bank-of-colombia-decision-in-september-20260630004643935"),
    ("COL-oct", "Colombia CB", "N", None, "central-bank-of-colombia-decision-in-october"),
    ("CN-CPI-jul", "China CPI", "N", None, "july-inflation-china-annual"),
    ("CN-CPI-aug", "China CPI", "N", None, "august-inflation-china-annual"),
    ("CN-CPI-sep", "China CPI", "N", None, "september-inflation-china-annual"),
    ("CN-CPI-oct", "China CPI", "N", None, "october-inflation-china-annual"),
]


def ts(s):
    s = s.replace("T", " ").replace("Z", "").split("+")[0].split(".")[0]
    return calendar.timegm(time.strptime(s[:19], "%Y-%m-%d %H:%M:%S"))


def build():
    ev = {e["slug"]: e for e in json.load(gzip.open("/home/user/polymarket-lab/data/gaps_sched_census/events_closed.json.gz"))}
    out = []
    for rid, series, cls, when, slug in EV:
        e = ev[slug]
        for m in e["markets"] or []:
            if float(m.get("volumeNum") or 0) < 5000:
                continue
            outs = json.loads(m["outcomes"]); pr = [float(x) for x in json.loads(m["outcomePrices"] or "[]")]
            if outs != ["Yes", "No"] or len(pr) != 2 or max(pr) < 0.99:
                print("skip", m["slug"], outs, pr); continue
            out.append({"release": rid, "series": series, "cls": cls, "T": utc(when) if when else None, "when": when,
                        "event": slug, "slug": m["slug"], "cond": m["conditionId"], "question": m["question"],
                        "vol": float(m["volumeNum"]), "closed_ts": ts(m["closedTime"]) if m.get("closedTime") else None,
                        "winner": outs[pr.index(max(pr))], "fee_type": m.get("feeType"),
                        "secondsDelay": m.get("secondsDelay")})
    json.dump(out, open(f"{D}/markets_s2.json", "w"), indent=0)
    print("markets", len(out))
    return out


def fetch(mk):
    CAP = 200_000
    for i, m in enumerate(sorted(mk, key=lambda m: m["vol"])):
        path = f"{D}/tapes/{m['cond']}.json.gz"
        if os.path.exists(path):
            continue
        stop_ts = (m["T"] - 7203) if m["T"] else (m["closed_ts"] - 43200)
        rows, crossed, n, status = [], False, 0, "complete"
        for r in dataapi.iter_trades(condition=m["cond"]):
            rows.append([r["timestamp"], r["side"], r.get("outcome_index"), r.get("outcome"), float(r["price"]),
                         float(r["size"]), r.get("proxy_wallet")])
            n += 1
            if r["timestamp"] < stop_ts:
                crossed = True
            if crossed and n % 1000 == 0:
                status = "stopped after crossing stop"; break
            if n >= CAP:
                status = "cap"; break
        tmp = path + ".tmp"
        with gzip.open(tmp, "wt") as f:
            json.dump({"cond": m["cond"], "status": status, "crossed": crossed, "n": n, "rows": rows}, f)
        os.replace(tmp, path)
        print(f"{i:3d} {m['release']:<12} vol={m['vol']:>10.0f} n={n:>7d} {status} {m['slug'][:60]}", flush=True)


if __name__ == "__main__":
    mk = build()
    if "--fetch" in sys.argv:
        fetch(mk)
    print("done")
