"""Auditor's own label computation from the IEM text dumps (no executor code imported).
Splits each dump on WMO header lines, takes the product time from DDHHMM (month chosen by the CLIMATE SUMMARY date),
reads MONTH TO DATE precipitation (CLI) and the monthly total (CLM), applies the dead rule U+0.05 and the CLM winner rule."""
import re, json, csv, datetime as dt
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
MON = {m: i+1 for i, m in enumerate("JANUARY FEBRUARY MARCH APRIL MAY JUNE JULY AUGUST SEPTEMBER OCTOBER NOVEMBER DECEMBER".split())}
HDR = re.compile(r"^(CDUS\d\d|CXUS\d\d) (K\w{3}) (\d{6})(?: (\w{3}))?\s*$", re.M)

def split(path):
    txt = open(path, errors="replace").read()
    ms = list(HDR.finditer(txt))
    for i, m in enumerate(ms):
        yield m.group(3), m.group(4), txt[m.start(): ms[i+1].start() if i+1 < len(ms) else len(txt)]

def ptime(ddhhmm, year, month):
    d, h, mi = int(ddhhmm[:2]), int(ddhhmm[2:4]), int(ddhhmm[4:])
    # product is issued on summary day or within the next 2 days; choose month making it closest
    best = None
    for (y, m) in [(year, month), (year + (month == 12), month % 12 + 1)]:
        try:
            t = dt.datetime(y, m, d, h, mi, tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        if best is None or abs((t - dt.datetime(year, month, 15, tzinfo=dt.timezone.utc)).days) < abs((best - dt.datetime(year, month, 15, tzinfo=dt.timezone.utc)).days):
            best = t
    return best

def num(s):
    s = s.strip().rstrip("R")
    if s == "T": return 0.0
    try: return float(s)
    except ValueError: return None

def cli(path):
    out = []
    for hh, flag, body in split(path):
        m = re.search(r"CLIMATE SUMMARY FOR (\w+) (\d+) (\d{4})", body)
        if not m: continue
        mo, day, yr = MON[m.group(1)], int(m.group(2)), int(m.group(3))
        i = body.find("PRECIPITATION (IN)")
        if i < 0: continue
        blk = body[i:i+1500]
        mm = re.search(r"MONTH TO DATE\s+(\S+)", blk)
        v = num(mm.group(1)) if mm else None
        t = ptime(hh, yr, mo)
        if t.day < day - 3 or (t - dt.datetime(yr, mo, day, tzinfo=dt.timezone.utc)).days > 3:
            t = None
        out.append(dict(mo=mo, day=day, t=t, mtd=v, hdr=hh, flag=flag))
    return out

def clm(path):
    out = []
    for hh, flag, body in split(path):
        m = re.search(r"CLIMATE SUMMARY FOR THE MONTH OF (\w+) (\d{4})", body)
        if not m: continue
        mo, yr = MON[m.group(1)], int(m.group(2))
        i = body.find("PRECIPITATION (INCHES)")
        mm = re.search(r"TOTALS\s+(\S+)", body[i:i+800]) if i >= 0 else None
        t = ptime(hh, yr, mo % 12 + 1 if True else mo)
        # CLM is issued in the following month
        nm, ny = mo % 12 + 1, yr + (mo == 12)
        t = dt.datetime(ny, nm, int(hh[:2]), int(hh[2:4]), int(hh[4:]), tzinfo=dt.timezone.utc)
        out.append(dict(mo=mo, t=t, total=num(mm.group(1)) if mm else None, hdr=hh, flag=flag))
    return out

def bounds(title):
    s = title.replace('"', '').replace("mm", "").replace("+", "")
    if s.startswith("<"): return 0.0, float(s[1:])
    if s.startswith(">"): return float(s[1:]), None
    a, b = s.split("-"); return float(a), float(b)

legs = list(csv.DictReader(open(D + "legs.csv")))
MN = {"september": 9, "october": 10, "november": 11}
res = {}
for st, code in (("NYC", "NYC"), ("SEA", "SEA")):
    C = cli(D + f"txt/CLI{code}.txt"); M = clm(D + f"txt/CLM{code}.txt")
    for mname, mo in MN.items():
        cl = sorted([c for c in C if c["mo"] == mo and c["t"] is not None and c["mtd"] is not None], key=lambda c: c["t"])
        cm = sorted([c for c in M if c["mo"] == mo], key=lambda c: c["t"])
        ev = f"{st}-{mname}"
        r = dict(n_cli=len(cl), last_mtd=cl[-1]["mtd"] if cl else None, clm=[(c["t"].isoformat(), c["total"], c["flag"]) for c in cm], legs=[])
        tot = cm[0]["total"] if cm else None
        for L in legs:
            if L["city"] != st or L["month"] != mname: continue
            lo, hi = bounds(L["title"])
            dead = None
            if hi is not None:
                for c in cl:
                    if c["mtd"] >= hi + 0.05 - 1e-9:
                        dead = (c["t"].isoformat(), c["mtd"]); break
            win = tot is not None and lo <= tot and (hi is None or tot < hi)
            op = json.loads(L["op"]); settled = L["closed"] == "True" and op in (["1", "0"], ["0", "1"])
            r["legs"].append(dict(mid=L["mid"], title=L["title"], dead=dead, clm_winner=win, settled_yes=(op[0] == "1") if settled else None, closed=L["closedTime"]))
        res[ev] = r
json.dump(res, open("/home/user/polymarket-lab/studies/gaps/round2/r04_monthly_precipitation/audit/a1_labels.json", "w"), indent=1, default=str)
# compare with executor labels.json
X = json.load(open(D + "labels.json"))
for ev, r in res.items():
    xi = X.get(ev, {}).get("info", {})
    print(ev, "n_cli", r["n_cli"], "/", xi.get("n_cli"), "last", r["last_mtd"], "/", xi.get("last_cli_mtd"), "clm", r["clm"], "/", xi.get("clm_first_t"), xi.get("clm_first_total"))
    xl = {l["mid"]: l for l in X.get(ev, {}).get("legs", [])}
    for l in r["legs"]:
        x = xl.get(l["mid"], {})
        d = l["dead"][0] if l["dead"] else None
        ok = (d == x.get("dead_t")) and (l["clm_winner"] == x.get("clm_winner"))
        wrong = ""
        if l["settled_yes"] is not None:
            if l["dead"] and l["settled_yes"]: wrong = "DEAD-LABEL-WRONG"
            if l["clm_winner"] and not l["settled_yes"]: wrong = "WINNER-LABEL-WRONG"
        print("  ", l["title"], "dead", l["dead"], "win", l["clm_winner"], "settledYES", l["settled_yes"], "match_exec" if ok else f"DIFF exec dead={x.get('dead_t')} win={x.get('clm_winner')}", wrong)
