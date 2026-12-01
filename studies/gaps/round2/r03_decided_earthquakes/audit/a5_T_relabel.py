"""Audit RND2-03, part 5: own labels for class T (thresholds and countries, the only classes the specification's rule names),
two readings: (S) the executor's strict rule (any region-name event >= T-0.2 blocks every country's No) and (L) the literal
specification (an event counts for a country only if its place names the country). Catalogue: events.csv (parsed FDSN, checked
against the XML for preferred magnitude in a spot check below). Windows from labels.csv/unlabelled.csv rows (w0/w1 from labels when present).
Run: python3 -I a5_T_relabel.py <data_dir>"""
import sys, json, re
import pandas as pd
D = sys.argv[1]
E = pd.read_csv(f"{D}/events.csv"); E["t"] = pd.to_datetime(E.origin, utc=True, format="ISO8601")
STATES = set("Alabama Alaska Arizona Arkansas California Colorado Connecticut Delaware Florida Georgia Hawaii Idaho Illinois Indiana Iowa Kansas Kentucky Louisiana Maine Maryland Massachusetts Michigan Minnesota Mississippi Missouri Montana Nebraska Nevada Ohio Oklahoma Oregon Pennsylvania Tennessee Texas Utah Vermont Virginia Washington Wisconsin Wyoming".split()) | {"New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Rhode Island", "South Carolina", "South Dakota", "West Virginia", "CA", "AK", "HI", "NV"}
def country(pl):
    if "," not in str(pl): return None
    c = str(pl).rsplit(",", 1)[1].strip()
    return "United States" if c in STATES else c
E["country"] = E.place.map(country)
G = {}
for e in json.load(open(f"{D}/gamma/events_all.json")):
    for m in e["markets"]: G[m["conditionId"]] = (e["slug"], m)
L = pd.read_csv(f"{D}/labels.csv"); U = pd.read_csv(f"{D}/unlabelled.csv")
TL = L[L.cls.isin(["Tw", "Tc"])]; TU = U[U.cls.isin(["Tw", "Tc"])]
# window bounds: country month in ET; reuse the month of each event slug
def month_bounds(slug, question):
    for mon, (a, b) in {"august": ("2026-08-01T04:00", "2026-09-01T04:00"), "september": ("2026-09-01T04:00", "2026-10-01T04:00"),
                        "october": ("2026-10-01T04:00", "2026-11-01T04:00"), "november": ("2026-11-01T04:00", "2026-12-01T05:00")}.items():
        if mon in slug: return pd.Timestamp(a, tz="UTC"), pd.Timestamp(b, tz="UTC")
    return None, None
rows = []
for r in pd.concat([TL.assign(src="lab"), TU.assign(src="unl")]).itertuples():
    slug, m = G[r.cid]; q = r.question
    mt = re.search(r"(\d\.\d)\+", q); thr = float(mt.group(1)) if mt else None
    w0, w1 = month_bounds(slug, q)
    if slug.startswith("how-strong") or slug.startswith("megaquake"):
        w0 = pd.Timestamp(m["startDate"])  # worldwide "by <date>" markets count from market start
        cty = None
    else:
        cm = re.search(r"in (the )?([A-Z][A-Za-z ]+?) (this month|by)", q); cty = cm.group(2) if cm else None
    if thr is None or w0 is None: rows.append(dict(cid=r.cid, slug=slug, q=q, mine_S="?", mine_L="?", exec=getattr(r, "label", None) if r.src == "lab" else "unl")); continue
    ev = E[(E.t >= w0) & (E.t < w1)]
    full_cov = w0 >= pd.Timestamp("2026-08-18", tz="UTC")
    if cty is None:
        yes = ev[ev.pref_mag >= thr + 0.2]; band = ev[ev.pref_mag >= thr - 0.2]
        lab = "Yes" if len(yes) else ("No" if len(band) == 0 and full_cov else "unl")
        labS = labL = lab; dec = (yes.t.min() + pd.Timedelta(minutes=30)) if len(yes) else w1 + pd.Timedelta(hours=24)
    else:
        mine = ev[ev.country == cty]; unpl = ev[ev.country.isna() & (ev.pref_mag >= thr - 0.2)]
        yes = mine[mine.pref_mag >= thr + 0.2]; band = mine[mine.pref_mag >= thr - 0.2]
        if len(yes): labS = labL = "Yes"; dec = yes.t.min() + pd.Timedelta(minutes=30)
        else:
            dec = w1 + pd.Timedelta(hours=24)
            labL = "No" if len(band) == 0 and full_cov else "unl"
            labS = "No" if len(band) == 0 and len(unpl) == 0 and full_cov else "unl"
    op = json.loads(m["outcomePrices"]); oc = json.loads(m["outcomes"]); settled = oc[op.index("1")] if sorted(op) == ["0", "1"] else None
    ct = pd.Timestamp(m["closedTime"].replace(" ", "T").replace("+00", "+00:00"))
    dec = max(dec, pd.Timestamp(m["startDate"]))
    rows.append(dict(cid=r.cid, slug=slug[:60], q=q[:60], thr=thr, cty=cty, mine_S=labS, mine_L=labL, exec=r.label if r.src == "lab" else "unl",
                     settled=settled, dec=dec, closed=ct, window=int(ct > dec)))
R = pd.DataFrame(rows)
pd.set_option("display.width", 250)
print(R[["slug", "q", "mine_S", "mine_L", "exec", "settled", "dec", "window"]].to_string())
print("S-rule agrees with executor:", int((R.mine_S == R.exec).sum()), "of", len(R))
for k in ("mine_S", "mine_L"):
    lab = R[R[k].isin(["Yes", "No"])]
    print(k, "labelled", len(lab), "windows", int(lab.window.sum()), "disagree with settlement", int((lab[k] != lab.settled).sum()))
R.to_csv(sys.argv[0].replace(".py", ".csv"), index=False)
# spot check of events.csv against the XML (hash-fixed sample of 20 events): preferred magnitude and place
import hashlib, xml.etree.ElementTree as ET
ids = set(sorted(E.eid, key=lambda s: hashlib.sha256(s.encode()).hexdigest())[:20])
ok = n = 0
for _, el in ET.iterparse(f"{D}/fdsn_all_mags.xml"):
    if not el.tag.endswith("}event"): continue
    eid = [v for k, v in el.attrib.items() if k.endswith("eventid")][0]
    if eid in ids:
        ns = el.tag[:-5]
        pm = el.find(ns + "preferredMagnitudeID").text
        mag = [mm for mm in el.findall(ns + "magnitude") if mm.attrib["publicID"] == pm][0]
        v = float(mag.find(ns + "mag").find(ns + "value").text)
        place = [d.find(ns + "text").text for d in el.findall(ns + "description") if d.find(ns + "type").text == "earthquake name"][0]
        e = E[E.eid == eid].iloc[0]; n += 1
        ok += int(abs(v - e.pref_mag) < 1e-6 and place == e.place)
    el.clear()
print("XML spot check: preferred magnitude and place match events.csv in", ok, "of", n, "hash-sampled events")
print("events in csv", len(E))
