"""Deciding numbers and tables (NOTES_IMPL.md).  Reads data/.../{takes,evals,windows}.csv, labels.json, products.json, legs.csv. Writes out/*.csv and
out/numbers.json.   Run: python3 -I s4_tables.py"""
import json, csv, collections, statistics, datetime as dt
D = "/home/user/polymarket-lab/data/r04_monthly_precipitation/"
O = "/home/user/polymarket-lab/studies/gaps/round2/r04_monthly_precipitation/out/"
T = list(csv.DictReader(open(D + "takes.csv")))
E = list(csv.DictReader(open(D + "evals.csv")))
W = list(csv.DictReader(open(D + "windows.csv")))
LAB = json.load(open(D + "labels.json"))
PR = json.load(open(D + "products.json"))
LEGS = list(csv.DictReader(open(D + "legs.csv")))
f = float
def wcsv(name, rows):
    if not rows: return
    with open(O + name, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)

# ---- deciding number D (scored takes only)
scored = [r for r in T if r["net"] not in ("", None)]
unsc = [r for r in T if r["net"] in ("", None)]
def tot(rows, k="net"): return sum(f(r[k]) for r in rows)
D_all = tot(scored); D_live = tot([r for r in scored if r["live"] == "True"])
by_ev = collections.defaultdict(lambda: dict(gross=0.0, net=0.0, takes=0, size=0.0))
for r in scored:
    a = by_ev[r["ev"]]; a["gross"] += f(r["gross_usd"]); a["net"] += f(r["net"]); a["takes"] += 1; a["size"] += f(r["size"])
by_kind = collections.defaultdict(lambda: dict(gross=0.0, net=0.0, takes=0))
for r in scored:
    a = by_kind[r["kind"] + "/" + ("right" if r["label_right"] == "True" else "wrong")]; a["gross"] += f(r["gross_usd"]); a["net"] += f(r["net"]); a["takes"] += 1
# hindsight-free reading: every label taken as right
D_at_label = tot(T, "net_at_label")
D_at_label_scored = tot(scored, "net_at_label")

# ---- clusters
evs = sorted(by_ev.items(), key=lambda kv: -abs(kv[1]["net"]))
gross_total = sum(v["gross"] for v in by_ev.values())
def share(n):
    s_net = sum(v["net"] for _, v in evs[:n]); s_g = sum(v["gross"] for _, v in sorted(by_ev.items(), key=lambda kv: -kv[1]["gross"])[:n])
    return dict(top=n, share_of_net=(s_net / D_all if D_all else None), share_of_gross=(s_g / gross_total if gross_total else None))
clusters = [share(1), share(3), share(10)]

# ---- halves: scored windows ordered by decision time, earlier half / later half
sw = [w for w in W if w["status"] == "evaluated" and w["label_right"] in ("True", "False")]
sw.sort(key=lambda w: w["decision_utc"])
half = len(sw) // 2
h1 = {w["widx"] for w in sw[:half]}; h2 = {w["widx"] for w in sw[half:]}
halves = dict(
    first_half_windows=len(h1), second_half_windows=len(h2),
    first_half_net=sum(f(r["net"]) for r in scored if r["widx"] in h1), second_half_net=sum(f(r["net"]) for r in scored if r["widx"] in h2),
    first_half_cut=sw[half - 1]["decision_utc"], second_half_from=sw[half]["decision_utc"])

# ---- M: winner ask at CLM + 10 min
first_ev = {}
for w in W:
    if w["kind"] == "winner":
        fe = json.loads(w["first_eval"]) if w.get("first_eval") else None
        ask = None
        if fe is not None:
            ask = fe["best_yes_ask"] if fe["n_asks"] > 0 else None
        first_ev[w["ev"]] = dict(status=w["status"], first=fe, ask=ask)
vals_empty1 = []; vals_excl = []
for ev, v in first_ev.items():
    if v["first"] is None: continue
    vals_empty1.append(v["ask"] if v["ask"] is not None else 1.0)
    if v["ask"] is not None: vals_excl.append(v["ask"])
M_empty1 = statistics.median(vals_empty1) if vals_empty1 else None
M_excl = statistics.median(vals_excl) if vals_excl else None

# ---- label check L
gam = {r["mid"]: r["op"] for r in LEGS}
rows_lab = []
ev_mismatch = []
for key, ev in LAB.items():
    info = ev["info"]
    settled = all(gam[l["mid"]] in ('["1", "0"]', '["0", "1"]') for l in ev["legs"])
    clm_w = [l["title"] for l in ev["legs"] if l["clm_winner"]]
    gam_w = [l["title"] for l in ev["legs"] if gam[l["mid"]] == '["1", "0"]']
    dead_wrong = [l["title"] for l in ev["legs"] if l["dead_t"] and gam[l["mid"]] == '["1", "0"]']
    rows_lab.append(dict(event=key, settled=settled, clm_first_utc=info["clm_first_t"], clm_total=info["clm_first_total"], clm_bracket=";".join(clm_w), gamma_winner=";".join(gam_w),
                         winner_agrees=(clm_w == gam_w) if (settled and info["clm_first_t"]) else "", dead_labels=sum(1 for l in ev["legs"] if l["dead_t"]), dead_labels_wrong=len(dead_wrong),
                         last_cli_utc=info["last_cli_t"], last_cli_mtd=info["last_cli_mtd"], n_cli=info["n_cli"], clm_versions=len(info["clm_all"])))
wcsv("events.csv", rows_lab)
L_dead_wrong = sum(r["dead_labels_wrong"] for r in rows_lab)
L_winner_wrong = sum(1 for r in rows_lab if r["winner_agrees"] is False)

# ---- windows table
wrows = []
nets = collections.defaultdict(float); gross = collections.defaultdict(float); tk = collections.Counter()
for r in scored:
    nets[r["widx"]] += f(r["net"]); gross[r["widx"]] += f(r["gross_usd"]); tk[r["widx"]] += 1
nets_l = collections.defaultdict(float)
for r in T: nets_l[r["widx"]] += f(r["net_at_label"])
askmin = {}
for r in E:
    if r["kind"] == "winner":
        a = f(r["best_yes_ask"]); k = r["widx"]
        askmin.setdefault(k, [])
        askmin[k].append(a)
def _p(x):
    x = x.replace(" ", "T")
    if "+" not in x[10:]: x += "+00:00"
    return dt.datetime.fromisoformat(x)
END_ARCH = dt.datetime(2026, 12, 1, 0, 0, tzinfo=dt.timezone.utc)
def _wm(w):
    if w['status'] != 'evaluated': return ''
    end = min(_p(w['close_utc']) if w['close_utc'] else END_ARCH, END_ARCH)
    return round((end - _p(w['decision_utc'])).total_seconds() / 60)
def _ws(w):
    m = _wm(w)
    return '' if m == '' else round(int(w['evals']) / max(1, m), 3)
for w in W:
    fe = json.loads(w["first_eval"]) if w.get("first_eval") else {}
    ws = askmin.get(w["widx"], [])
    wrows.append(dict(widx=w["widx"], kind=w["kind"], event=w["ev"], bracket=w["title"], decision_utc=w["decision_utc"], close_utc=w["close_utc"], status=w["status"], hours_with_book=w["hours_fetched"],
                      eval_times=w["evals"], eval_times_live=w.get("evals_live", ""), takes=w.get("takes", ""), label_right=w.get("label_right", ""),
                      net_usd=round(nets.get(w["widx"], 0.0), 2) if w["label_right"] in ("True", "False") else "", gross_taken_usd=round(gross.get(w["widx"], 0.0), 2),
                      net_if_label_right_usd=round(nets_l.get(w["widx"], 0.0), 2),
                      first_best_yes_bid=fe.get("best_yes_bid", ""), first_best_yes_ask=fe.get("best_yes_ask", ""), first_asks_displayed=fe.get("n_asks", ""),
                      window_minutes=_wm(w), eval_share_of_window=_ws(w), min_best_yes_ask_in_eval_times=min(ws) if ws else "", evals_best_ask_le_0985=sum(1 for a in ws if a <= 0.985) if ws else ""))
wcsv("windows.csv", wrows)

# ---- CLI / CLM / CF6 consistency
cons = []
for key, ev in LAB.items():
    city, mon = key.split("-"); info = ev["info"]
    ym = {"september": [2026, 9], "october": [2026, 10], "november": [2026, 11]}[mon]
    cf6 = [c for c in PR[city]["cf6"] if c["month"] == ym and c["ndays"] >= {9: 30, 10: 31, 11: 30}[ym[1]]]
    clm = [c for c in PR[city]["clm"] if c["month"] == ym]
    cons.append(dict(event=key, last_cli_mtd=info["last_cli_mtd"], last_cli_utc=info["last_cli_t"], cf6_total=cf6[0]["total"] if cf6 else "", cf6_utc=cf6[0]["t"][:16] if cf6 else "",
                     clm_first_total=clm[0]["total"] if clm else "", clm_first_utc=clm[0]["t"][:16] if clm else "", clm_versions=len(clm)))
wcsv("cli_cf6_clm_consistency.csv", cons)

# ---- dead-leg / edge table (labels) is out/labels_by_leg.csv from s1; add counts
sample = dict(events_total=9, events_with_label_source=6, london_events_left_out=3, events_with_clm=4, events_with_winner_window=len([1 for w in W if w["kind"] == "winner" and w["status"] == "evaluated"]),
              legs_total=60, legs_us=39, legs_london=21, windows_total=len(W), windows_evaluated=sum(1 for w in W if w["status"] == "evaluated"),
              windows_closed_before_decision=sum(1 for w in W if w["status"] == "closed_before_decision"),
              hours_planned=40, hours_loaded=len({r["eval_utc"][:13] for r in E}), eval_times=len(E), eval_times_live=sum(1 for r in E if r["live"] == "True"), takes=len(T), takes_scored=len(scored), takes_unscored=len(unsc))
nums = dict(D_scored_all=D_all, D_scored_live=D_live, D_at_label_all=D_at_label, D_at_label_scored=D_at_label_scored, by_event=by_ev, by_kind=by_kind, clusters=clusters, halves=halves,
            M_empty_counts_as_1=M_empty1, M_excluding_empty=M_excl, first_ev=first_ev, L_dead_wrong=L_dead_wrong, L_winner_wrong=L_winner_wrong, sample=sample,
            unscored_takes=dict(n=len(unsc), gross=tot(unsc, "gross_usd"), net_at_label=tot(unsc, "net_at_label")), gross_total_scored=gross_total)
json.dump(nums, open(O + "numbers.json", "w"), indent=1, default=float)
print(json.dumps(nums, indent=1, default=float))

# decisive small table
dec = [dict(item="D total net value, scored takes, all evaluation times (USD)", value=round(D_all, 2)),
       dict(item="D live evaluation times only (USD)", value=round(D_live, 2)),
       dict(item="D if every label were right (information, scored takes)", value=round(D_at_label_scored, 2)),
       dict(item="M median winner ask at CLM+10 min (empty ask = 1.00)", value=M_empty1),
       dict(item="M excluding events with no ask", value=M_excl),
       dict(item="labels wrong, dead legs", value=L_dead_wrong), dict(item="winner brackets that differ from settlement (events)", value=L_winner_wrong),
       dict(item="events with usable label and book (of 9)", value=sample["events_with_winner_window"])]
wcsv("decisive.csv", dec)
