"""Parse CLI / CLM / CF6 text products (IEM AFOS archive), build brackets, dead times and winners per NOTES_IMPL.md.
Writes data/.../products.json and out/*.csv.  Run: python3 -I s1_products.py"""
import re, json, csv, datetime as dt, calendar
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
O = "/home/user/polymarket-lab/studies/gaps/round2/r04_monthly_precipitation/out/"
MONTHS = {m.upper(): i for i, m in enumerate(calendar.month_name) if m}
STN = {"NYC": ("CLINYC", "CLMNYC", "CF6NYC"), "SEA": ("CLISEA", "CLMSEA", "CF6SEA")}

def split(path):
    t = open(path).read()
    return [p for p in t.split("\x01") if p.strip()]

def issue_dt(p):
    h = re.search(r"\n([A-Z]{4}\d\d) (K[A-Z]{3}) (\d\d)(\d\d)(\d\d)[^\n]*", p)
    dd, hh, mm = int(h.group(3)), int(h.group(4)), int(h.group(5))
    if "CF6" in p[:80]:
        mo = re.search(r"MONTH:\s+([A-Z]+)\s*\n\s*YEAR:\s+(\d{4})", p)
        y, mth = int(mo.group(2)), MONTHS[mo.group(1)]
        nlen = calendar.monthrange(y, mth)[1]
        days = len(re.findall(r"(?m)^\s*(\d{1,2})\s+\d+\s+\d+\s+\d+\s+-?\d+", p))
        if days >= nlen and dd < 15:
            y, mth = (y + 1, 1) if mth == 12 else (y, mth + 1)
        return dt.datetime(y, mth, dd, hh, mm, tzinfo=dt.timezone.utc), h.group(0).strip()
    # local issue line, e.g. "436 PM EDT THU OCT 01 2026"
    m = re.search(r"\n\s*(\d{3,4}) ([AP])M ([A-Z]{3}) [A-Z]{3} ([A-Z]{3}) (\d\d) (\d{4})", p)
    ly, lmo, ld = int(m.group(6)), MONTHS[{"JAN": "JANUARY", "FEB": "FEBRUARY", "MAR": "MARCH", "APR": "APRIL", "MAY": "MAY", "JUN": "JUNE", "JUL": "JULY", "AUG": "AUGUST", "SEP": "SEPTEMBER", "OCT": "OCTOBER", "NOV": "NOVEMBER", "DEC": "DECEMBER"}[m.group(4)]], int(m.group(5))
    base = dt.date(ly, lmo, ld)
    best = None
    for off in (-3, -2, -1, 0, 1, 2, 3):
        d = base + dt.timedelta(days=off)
        if d.day == dd:
            best = d; break
    return dt.datetime(best.year, best.month, best.day, hh, mm, tzinfo=dt.timezone.utc), h.group(0).strip()

def val(s):
    s = s.strip().rstrip("RrEe*")
    if s == "T": return 0.0
    if s in ("M", "MM", ""): return None
    return float(s)

def parse_cli(p):
    m = re.search(r"CLIMATE SUMMARY FOR ([A-Z]+) (\d+) (\d{4})", p)
    if not m: return None
    mon, day, yr = MONTHS[m.group(1)], int(m.group(2)), int(m.group(3))
    i = p.find("PRECIPITATION (IN)")
    if i < 0: return dict(month=(yr, mon), day=day, mtd=None, today=None, prelim="VALID TODAY AS OF" in p)
    blk = p[i:i + 700]
    mt = re.search(r"MONTH TO DATE\s+(\S+)", blk)
    td = re.search(r"TODAY\s+(\S+)", blk)
    return dict(month=(yr, mon), day=day, mtd=val(mt.group(1)) if mt else None, today=val(td.group(1)) if td else None, prelim="VALID TODAY AS OF" in p)

def parse_clm(p):
    m = re.search(r"CLIMATE SUMMARY FOR THE MONTH OF ([A-Z]+) (\d{4})", p)
    if not m: return None
    i = p.find("PRECIPITATION (INCHES)")
    tot = re.search(r"\n\s*TOTALS\s+(\S+)", p[i:i + 600])
    return dict(month=(int(m.group(2)), MONTHS[m.group(1)]), total=val(tot.group(1)) if tot else None)

def parse_cf6(p):
    # CF6: rows of days, last "SM" line holds the sum in the PR column
    m = re.search(r"MONTH:\s+([A-Z]+)\s*\n\s*YEAR:\s+(\d{4})", p)
    if not m: return None
    tot = 0.0; nd = 0; miss = 0
    a = p.find("=====\n\n"); b = p.find("\n\n", a + 8) if False else p.find("\n SM")
    b = b if b > 0 else p.find("SM ", a)
    body = p[a:b] if a > 0 and b > a else p
    for line in body.split("\n"):
        mm_ = re.match(r"^\s*(\d{1,2})\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s", line)
        if mm_ and 1 <= int(mm_.group(1)) <= 31:
            v = val(mm_.group(8))
            nd += 1
            if v is None: miss += 1
            else: tot += v
    return dict(month=(int(m.group(2)), MONTHS[m.group(1)]), total=round(tot, 2), ndays=nd, missing=miss, final="#FINAL" in p)

prods = {}
bad = []
for city, (cli, clm, cf6) in STN.items():
    out = {"cli": [], "clm": [], "cf6": []}
    for kind, pil, fn in (("cli", cli, parse_cli), ("clm", clm, parse_clm), ("cf6", cf6, parse_cf6)):
        for p in split(D + f"txt/{pil}.txt"):
            try:
                t, h = issue_dt(p)
                r = fn(p)
            except Exception as e:
                bad.append((pil, str(e)[:60])); continue
            if r is None:
                bad.append((pil, "noparse")); continue
            r["t"] = t.isoformat(); r["hdr"] = h; r["cor"] = bool(re.search(r"\b(COR|RRA|CCA|RRB)\b", h))
            r["month"] = list(r["month"])
            out[kind].append(r)
        out[kind].sort(key=lambda r: r["t"])
    prods[city] = out
print("parse problems", len(bad), bad[:5])
json.dump(prods, open(D + "products.json", "w"))

# legs
legs = list(csv.DictReader(open(D + "legs.csv")))
def bounds(title, city):
    t = title.replace('"', "").replace("mm", "").replace("+", "")
    if title.startswith("<"): return (0.0, float(t[1:]))
    if title.startswith(">") : return (float(t[1:]), None)
    if title.endswith("mm+"): return (float(t), None)
    a, b = t.split("-"); return (float(a), float(b))
MON = {"september": (2026, 9), "october": (2026, 10), "november": (2026, 11)}
rows = []
for L in legs:
    if L["city"] == "LON": continue
    lo, hi = bounds(L["title"], L["city"])
    L["lo"], L["hi"] = lo, hi
    L["ym"] = MON[L["month"]]
    rows.append(L)

res = {}
tabs = []
for (city, mon), ym in sorted({(L["city"], L["month"]): L["ym"] for L in rows}.items(), key=lambda x: (x[1], x[0][0])):
    P = prods[city]
    ev = [L for L in rows if L["city"] == city and L["month"] == mon]
    clis = [c for c in P["cli"] if tuple(c["month"]) == ym and c["mtd"] is not None]
    skipped = [c for c in P["cli"] if tuple(c["month"]) == ym and c["mtd"] is None]
    clms = [c for c in P["clm"] if tuple(c["month"]) == ym]
    first_clm = clms[0] if clms else None
    last_mtd = clis[-1]["mtd"] if clis else None
    info = dict(city=city, month=mon, event=ev[0]["event"], n_cli=len(clis), n_cli_skipped=len(skipped), last_cli_t=clis[-1]["t"] if clis else None, last_cli_mtd=last_mtd,
                clm_first_t=first_clm["t"] if first_clm else None, clm_first_total=first_clm["total"] if first_clm else None,
                clm_all=[(c["t"], c["total"], c["cor"]) for c in clms])
    legsres = []
    for L in ev:
        lo, hi = L["lo"], L["hi"]
        dead_t = dead_mtd = None
        if hi is not None:
            for c in clis:
                if c["mtd"] >= hi + 0.05 - 1e-9:
                    dead_t, dead_mtd = c["t"], c["mtd"]; break
        win = None
        if first_clm and first_clm["total"] is not None:
            v = first_clm["total"]
            win = (v >= lo - 1e-9) and (hi is None or v < hi - 1e-9)
        # bracket reached on final CLI but within margin
        edge = hi is not None and last_mtd is not None and (hi <= last_mtd < hi + 0.05)
        legsres.append(dict(mid=L["mid"], title=L["title"], lo=lo, hi=hi, dead_t=dead_t, dead_mtd=dead_mtd, clm_winner=win, edge_not_dead=edge, op=L["op"], closedTime=L["closedTime"]))
    res[f"{city}-{mon}"] = dict(info=info, legs=legsres)
    for r in legsres:
        tabs.append(dict(city=city, month=mon, title=r["title"], lo=r["lo"], hi=r["hi"], dead_cli_utc=r["dead_t"], dead_mtd=r["dead_mtd"], decision_utc=(dt.datetime.fromisoformat(r["dead_t"]) + dt.timedelta(minutes=10)).isoformat() if r["dead_t"] else "", clm_winner=r["clm_winner"], edge_not_dead=r["edge_not_dead"], gamma_op=r["op"], gamma_closedTime=r["closedTime"]))
json.dump(res, open(D + "labels.json", "w"), indent=1, default=str)
with open(O + "labels_by_leg.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=tabs[0].keys()); w.writeheader(); w.writerows(tabs)
for k, v in res.items():
    i = v["info"]
    print(k, "CLIs", i["n_cli"], "skipped", i["n_cli_skipped"], "last CLI", i["last_cli_t"], i["last_cli_mtd"], "| CLM", i["clm_all"])
