"""Labels (NOTES_IMPL.frozen.md, "Labelling rules"): gamma earthquake markets x the FDSN catalogue -> data/.../labels.csv, unlabelled.csv.
Run: python3 -I labels.py"""
import csv, json, re, collections
from datetime import datetime, timedelta, timezone
D = "/home/user/polymarket-lab/data/r03_decided_earthquakes/"
OUT = "/home/user/polymarket-lab/studies/gaps/round2/r03_decided_earthquakes/out/"
UTC = timezone.utc
DELTA = 0.2
CAT_FROM = datetime(2026, 8, 18, tzinfo=UTC)
CAT_TO = datetime(2026, 12, 1, tzinfo=UTC)
LAST_CLOSE = datetime(2026, 11, 30, 23, 59, tzinfo=UTC)
MONTHS = {m: i + 1 for i, m in enumerate("january february march april may june july august september october november december".split())}
STATE_SET = {"Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado", "Connecticut", "Delaware", "Florida", "Georgia", "Hawaii", "Idaho", "Illinois",
    "Indiana", "Iowa", "Kansas", "Kentucky", "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota", "Mississippi", "Missouri", "Montana",
    "Nebraska", "Nevada", "New Hampshire", "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota", "Ohio", "Oklahoma", "Oregon", "Pennsylvania",
    "Rhode Island", "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont", "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming",
    "District of Columbia"}

def et_offset(dt):
    return timedelta(hours=-4) if dt < datetime(2026, 11, 1, 6, tzinfo=UTC) else timedelta(hours=-5)

def et_midnight(y, m, d):
    """UTC instant of 00:00 ET on the given date"""
    local = datetime(y, m, d)
    guess = local - timedelta(hours=-4)
    guess = guess.replace(tzinfo=UTC)
    return local.replace(tzinfo=UTC) - et_offset(guess)

def pt(s):
    if not s:
        return None
    s = s.replace("Z", "+00:00").replace(" ", "T")
    if re.search(r"\+00$", s):
        s += ":00"
    s = re.sub(r"\+00:00:00$", "+00:00", s)
    return datetime.fromisoformat(s).astimezone(UTC)

# ---- catalogue ----
CAT = []
for r in csv.DictReader(open(D + "events.csv")):
    CAT.append(dict(eid=r["eid"], t=pt(r["origin"]), mag=float(r["pref_mag"]), place=r["place"]))
CAT.sort(key=lambda e: e["t"])

def country_of(place):
    if "," not in place:
        return None
    last = place.rsplit(",", 1)[1].strip()
    if last in STATE_SET or last == "United States":
        return "United States"
    return last

def add30(e):
    return e["t"] + timedelta(minutes=30)

# ---- markets ----
ev = json.load(open(D + "gamma/events_all.json"))
rows, unl, excl = [], [], []
def mk_base(e, m, cls):
    toks = json.loads(m["clobTokenIds"]); outs = json.loads(m["outcomes"]); pr = json.loads(m["outcomePrices"])
    win = None
    if m.get("closed") and sorted(pr) == ["0", "1"]:
        win = outs[pr.index("1")]
    fs = m.get("feeSchedule") or {}
    return dict(cid=m["conditionId"], event=e["slug"], cls=cls, question=m["question"], tok_yes=toks[0] if outs[0] == "Yes" else toks[1],
                tok_no=toks[1] if outs[0] == "Yes" else toks[0], settled=win or "", closed_time=(pt(m.get("closedTime")).isoformat() if m.get("closedTime") else ""),
                start=m.get("startDate") or "", fee_rate=fs.get("rate", ""), delay=m.get("secondsDelay", 0), prices=m["outcomePrices"], closed=m.get("closed"))

def month_end_et(y, mo):
    ny, nm = (y + (mo == 12), 1 if mo == 12 else mo + 1)
    return et_midnight(ny, nm, 1)

def decide_threshold(T, w0, w1, country=None):
    """returns (label, decision_time, note)"""
    inwin = [e for e in CAT if w0 <= e["t"] < w1]
    def named(e):
        return country is None or country_of(e["place"]) == country
    yes = [e for e in inwin if e["mag"] >= T + DELTA - 1e-9 and named(e)]
    if yes:
        return "Yes", add30(yes[0]) , f"event {yes[0]['eid']} M{yes[0]['mag']}"
    band_named = [e for e in inwin if e["mag"] >= T - DELTA + 1e-9 - 1e-9 and e["mag"] < T + DELTA - 1e-9 and named(e)]
    unplaced = [e for e in inwin if country is not None and e["mag"] >= T - DELTA - 1e-9 and country_of(e["place"]) is None]
    if band_named:
        return None, None, f"band event {band_named[0]['eid']} M{band_named[0]['mag']}"
    if unplaced:
        return None, None, f"unplaced event {unplaced[0]['eid']} M{unplaced[0]['mag']} {unplaced[0]['place']}"
    # also events exactly at T-0.2 are in band: handled by >= above (mag >= T-0.2 counts as 'possibly in')
    return "No", w1 + timedelta(hours=24), "no event >= T-0.2" if country is None else "no named/unplaced event >= T-0.2"

for e in ev:
    s = e["slug"]
    ms = e["markets"]
    if (e.get("endDate") or "")[:10] < "2026-08-18":
        continue
    cls = None
    if s.startswith("how-many-5pt5") or s.startswith("how-many-6pt5"):
        cls = "N"
    elif s.startswith("biggest-earthquake-"):
        cls = "D"
    elif s.startswith("how-strong-of-an-earthquake-will-occur-worldwide-by") or s.startswith("megaquake-by-"):
        cls = "Tw"
    elif s.startswith("where-will-a-6pt0"):
        cls = "Tc"
    if cls is None:
        end = (e.get("endDate") or "")[:10]
        if end >= "2026-08-18":
            excl.append((s, end, e["closed"], "not a catalogue-labelled class (annual / open / unrelated)"))
        continue
    # window geometry
    if cls == "N":
        m = re.search(r"(%s)-(\d+)-(%s)-(\d+)" % ("|".join(MONTHS), "|".join(MONTHS)), s)
        mo1, d1 = MONTHS[m.group(1)], int(m.group(2))
        w0 = et_midnight(2026, mo1, d1)
        w1 = w0 + timedelta(days=7)
        # week end in ET midnight (handles the DST change)
        w1 = et_midnight(*( (w0 + timedelta(days=7, hours=12)).year, (w0 + timedelta(days=7, hours=12)).month, (w0 + timedelta(days=7, hours=12)).day))
        T = 5.5 if "5pt5" in s else 6.5
    elif cls == "D":
        d = datetime.strptime(s.rsplit("biggest-earthquake-", 1)[1], "%Y-%m-%d").replace(tzinfo=UTC)
        w0, w1 = d, d + timedelta(days=1)
    elif cls == "Tw":
        mo = [MONTHS[k] for k in MONTHS if f"by-{k}" in s or f"-{k}-" in s or s.endswith(k)]
        mo = MONTHS[re.search(r"by-(\w+?)-", s + "-").group(1)]
        w1 = month_end_et(2026, mo)
        w0 = pt(ms[0]["startDate"]) if ms[0].get("startDate") else None
    else:  # Tc
        if "by-august-31" in s:
            w0, w1 = pt(ms[0]["startDate"]), datetime(2026, 9, 1, tzinfo=UTC)   # description: month end in UTC, from market creation
        else:
            mo = MONTHS[re.search(r"end-of-(\w+)", s).group(1)]
            w0, w1 = et_midnight(2026, mo, 1), month_end_et(2026, mo)
    for m in ms:
        b = mk_base(e, m, cls)
        mstart = pt(m.get("startDate")) or w0
        ct = pt(m.get("closedTime")) if m.get("closedTime") else None
        b.update(w0=w0.isoformat(), w1=w1.isoformat())
        if not (b["closed"] and b["settled"] and ct and ct <= LAST_CLOSE):
            excl.append((m["slug"], str(ct), b["closed"], f"not settled 0/1 by 2026-11-30 (prices {b['prices']})")); continue
        if w1 <= CAT_FROM:
            excl.append((m["slug"], "", "", "window ends before the catalogue pull")); continue
        covered_start = w0 >= CAT_FROM
        q = m["question"]
        res = []   # list of (label, decision_time, note)
        if cls == "N":
            c0 = list(CAT)
            robust = [x for x in CAT if w0 <= x["t"] < w1 and x["mag"] >= T + DELTA - 1e-9]
            poss = [x for x in CAT if w0 <= x["t"] < w1 and x["mag"] >= T - DELTA - 1e-9]
            if not covered_start:
                unl.append(dict(b, reason="window starts before the catalogue pull", note="")); continue
            mm = re.search(r"≤\s*(\d+)", q); kind = None
            if mm: kind, K = "le", int(mm.group(1))
            elif re.search(r"more than (\d+)", q): kind, K = "gt", int(re.search(r"more than (\d+)", q).group(1))
            else:
                mm = re.search(r"there be (\d+) earthquake", q); kind, K = "eq", int(mm.group(1))
            r_, p_ = len(robust), len(poss)
            label = dt = note = None
            if kind in ("le", "eq") and r_ >= K + 1 and kind == "le":
                label, dt, note = "No", add30(robust[K]), f"robust count passed {K}"
            elif kind == "eq" and r_ >= K + 1:
                label, dt, note = "No", add30(robust[K]), f"robust count passed {K}"
            elif kind == "gt" and r_ >= K + 1:
                label, dt, note = "Yes", add30(robust[K]), f"robust count reached {K+1}"
            else:
                cs = range(r_, p_ + 1)
                if kind == "le": outs = {c <= K for c in cs}
                elif kind == "gt": outs = {c > K for c in cs}
                else: outs = {c == K for c in cs}
                if len(outs) == 1:
                    label = "Yes" if outs.pop() else "No"; dt = w1 + timedelta(hours=24); note = f"count {r_}..{p_} at window end"
            if label is None:
                unl.append(dict(b, reason="count in band", note=f"r={r_} p={p_}")); continue
        elif cls == "D":
            if w0 < CAT_FROM:
                unl.append(dict(b, reason="day before catalogue pull", note="")); continue
            qq = q
            if re.search(r"under ([\d.]+)", qq): lo, hi = -9.0, float(re.search(r"under ([\d.]+)", qq).group(1)) - 0.05
            elif re.search(r"([\d.]+) or more", qq): lo, hi = float(re.search(r"([\d.]+) or more", qq).group(1)) - 0.05, 99.0
            else:
                mm = re.search(r"([\d.]+) to ([\d.]+)", qq); lo, hi = float(mm.group(1)) - 0.05, float(mm.group(2)) + 0.05
            day = [x for x in CAT if w0 <= x["t"] < w1]
            label = dt = note = None
            Lt = -9.0
            for x in day:
                Lt = max(Lt, x["mag"] - DELTA)
                if hi <= Lt + 1e-9:
                    label, dt, note = "No", add30(x), f"running lower bound {Lt:.1f} >= bracket top {hi:.2f}"; break
            if label is None:
                L = max([x["mag"] - DELTA for x in day] or [0.0]); U = max([x["mag"] + DELTA for x in day] or [5.2])
                if lo <= L and U < hi: label = "Yes"
                elif U < lo or L >= hi: label = "No"
                if label: dt, note = w1 + timedelta(hours=24), f"day interval [{L:.1f},{U:.1f}]"
            if label is None:
                unl.append(dict(b, reason="day maximum in band", note="")); continue
        else:
            thr = float(re.search(r"([\d.]+)\+", q).group(1)) if re.search(r"([\d.]+)\+", q) else (8.0 if cls == "Tw" else 6.0)
            country = None
            if cls == "Tc":
                mm = re.search(r"in (?:the )?([A-Za-z ]+?)(?: this month| by [A-Za-z]+ \d+)?\?", q)
                country = mm.group(1).strip()
            start = mstart if cls == "Tw" else (mstart if "by-august-31" in s else w0)
            if cls in ("Tw", "Tc") and start < CAT_FROM:
                # only Yes labels are valid when the window starts before the catalogue pull
                lab, dt, note = decide_threshold(thr, max(start, CAT_FROM), w1, country)
                if lab != "Yes":
                    unl.append(dict(b, reason="window starts before the catalogue pull (No needs full coverage)", note=note)); continue
                label = lab
            else:
                label, dt, note = decide_threshold(thr, start, w1, country)
                if label is None:
                    unl.append(dict(b, reason="band / unplaced", note=note)); continue
            if dt is not None and dt < mstart:
                dt = mstart; note += " (decision moved to market start)"
        if dt is None:
            continue
        if dt < mstart:
            dt = mstart; note = (note or "") + " (moved to market start)"
        late = ct <= dt
        b.update(label=label, decision=dt.isoformat(), note=note, late=int(late), agree=int(label == b["settled"]),
                 window_h=round((ct - dt).total_seconds() / 3600, 2))
        rows.append(b)

fn = ["cid", "event", "cls", "question", "label", "decision", "closed_time", "settled", "agree", "late", "window_h", "note", "tok_yes", "tok_no", "fee_rate", "delay", "w0", "w1", "start"]
with open(D + "labels.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fn, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
with open(D + "unlabelled.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["cid", "event", "cls", "question", "reason", "note", "settled", "closed_time"], extrasaction="ignore"); w.writeheader(); w.writerows(unl)
with open(D + "excluded.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["slug", "time", "closed", "reason"]); w.writerows(excl)
cnt = collections.Counter((r["cls"], r["label"], r["late"]) for r in rows)
print(len(rows), "labelled;", len(unl), "unlabelled;", len(excl), "excluded")
for k, v in sorted(cnt.items(), key=str): print(k, v)
print("disagree:", [(r["event"][:50], r["question"][:50], r["label"], r["settled"]) for r in rows if not r["agree"]])
