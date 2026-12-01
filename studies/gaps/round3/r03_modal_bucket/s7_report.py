"""Step 7: report period (after the tune variant is frozen in out/tune_selected.json) and the control. Usage: s7_report.py report | control"""
import csv, json, sys, time, collections, datetime as dtm
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lib import *
from engine import *
from stats_lib import *
from s6_run import run, flat, write, statuses, table, OUT


def month(r):
    return dtm.datetime.fromtimestamp(int(r["P"]), dtm.timezone.utc).strftime("%Y-%m")


def fmt(x, nd=3):
    return "nan" if x != x else f"{x:.{nd}f}"


def subs(rows):
    return [r for r in placed(rows)]


def write_tab(path, rows):
    if not rows:
        return
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, keys); w.writeheader(); w.writerows(rows)


def main():
    mode = sys.argv[1]
    sel = json.load(open(OUT / "tune_selected.json"))
    si = sel["selected"]
    ctx = Ctx()
    disc_e = set(open(OUT / "discovery_economics_events.txt").read().split())
    disc_c = set(open(OUT / "discovery_elon_events.txt").read().split())
    cands = {r["event"]: r for r in csv.DictReader(open(HERE / "candidates.csv"))}
    if mode == "report":
        period, group = "report", "main"
        res = run(ctx, period, group, range(8))
        write(OUT / "entries_report_main.csv", flat(period, group, "", res, False))
        print("entries written", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
        for vi in res:
            outcomes(ctx, res[vi])
        write(OUT / "orders_report_main.csv", flat(period, group, "", res, True))
        tb = table(period, group, res, "main")
        write_tab(OUT / "report_variants.csv", tb)
        rows = res[si]
        S = summary(rows)
        a, b, fbig, top3 = d3(rows)
        print("SELECTED", vname(si), S, top3)
        # by family / month / half / tier
        extra = []
        for fam in FAMS_MAIN:
            sub = [r for r in rows if r["family"] == fam]
            extra.append({"cut": "family=" + fam, **summary(sub)})
        for mo in sorted({month(r) for r in placed(rows)}):
            extra.append({"cut": "month=" + mo, **summary([r for r in rows if r["status"] == "placed" and month(r) == mo])})
        pl = sorted(placed(rows), key=lambda r: (r["T"], r["event"]))
        h = (len(pl) + 1) // 2
        extra.append({"cut": "half=first", **summary(pl[:h])})
        extra.append({"cut": "half=second", **summary(pl[h:])})
        for tier in ("A", "B"):
            extra.append({"cut": "econ_tier=" + tier, **summary([r for r in rows if r["family"] == "economics" and cands[r["event"]]["tier"] == tier])})
        oos = [r for r in rows if not ((r["family"] == "economics" and r["event"] in disc_e) or (r["family"] == "counters" and r["event"] in disc_c))]
        extra.append({"cut": "outside_discovery_events", **summary(oos)})
        extra.append({"cut": "inside_discovery_events", **summary([r for r in rows if r not in oos])})
        write_tab(OUT / "report_cuts.csv", extra)
        # variants of the rule on the selected variant
        alt = []
        for label, kw in (("no_liveness", {"live_on": False}), ("c=0", {"c": 0.0}), ("c=0.02", {"c": 0.02}), ("fee_rate_0.04", {"rate": 0.04}), ("tape_entry", {"tape_entry": True})):
            rr = run(ctx, period, group, [si], **kw)
            outcomes(ctx, rr[si])
            alt.append({"set": label, **summary(rr[si]), "statuses": json.dumps(statuses(rr)[si])})
            write(OUT / f"orders_report_{label.replace('=','').replace('.','')}.csv", flat(period, group, label + ":", rr, True)) if label in ("no_liveness",) else None
        alt.insert(0, {"set": "main(c=0.01, liveness on)", **summary(rows), "statuses": json.dumps(statuses(res)[si])})
        write_tab(OUT / "report_alternatives.csv", alt)
        for x in alt:
            print(x["set"], x["n"], fmt(x["D1"], 4), fmt(x["D2"], 4), x["statuses"])
        # statuses all variants
        write_tab(OUT / "report_statuses.csv", [{"variant": vname(vi), **{k: v for k, v in c.items()}} for vi, c in statuses(res).items()])
        # hit rate of the modal bucket (selected H) over all ladders with >= 3 buckets, and over in-band ones
        H = VARIANTS[si][0]
        hr = []
        for r in ctx.ladders(period, group):
            st = ctx.state(r, H)
            if st["n"] < 3:
                continue
            m = st["modal"]; ev = ctx.event(r["event"])[m["cid"]]
            try:
                op = [float(x) for x in jl(ev.get("outcomePrices"))]; pay = op[jl(ev.get("outcomes")).index("Yes")]
            except Exception:
                continue
            hr.append({"event": r["event"], "family": r["family"], "modal_title": m["title"], "modal_print": m["print"], "yes_payout": pay})
        write_tab(OUT / "report_modal_hits.csv", hr)
        print("hit", len(hr), sum(x["yes_payout"] for x in hr) / max(1, len(hr)), sum(x["modal_print"] for x in hr) / max(1, len(hr)))
        # INCONCLUSIVE inputs
        lads = ctx.ladders(period, group)
        hm = sum(1 for r in lads if ctx.state(r, H)["hist_missing"])
        reach3 = [x for x in rows if x["status"] not in ("n_lt3", "out_of_band")]
        lna = sum(1 for x in reach3 if x["status"] == "liveness_na")
        print("hist_missing", hm, "of", len(lads), "reach3", len(reach3), "liveness_na", lna)
        json.dump({"selected": vname(si), "summary": S, "D3_top3": top3, "hist_missing": hm, "n_ladders": len(lads), "reach3": len(reach3), "liveness_na": lna,
                   "oos_n": len(placed(oos)), "oos_D1": d1(oos)[0], "hit_n": len(hr)}, open(OUT / "report_decision_inputs.json", "w"), default=float)
    elif mode == "control":
        out = []
        for period in ("tune", "report"):
            res = run(ctx, period, "weather", [si])
            write(OUT / f"entries_{period}_weather.csv", flat(period, "weather", "", res, False))
            outcomes(ctx, res[si])
            write(OUT / f"orders_{period}_weather.csv", flat(period, "weather", "", res, True))
            out.append({"period": period, **summary(res[si]), "statuses": json.dumps(statuses(res)[si])})
        write_tab(OUT / "control_weather.csv", out)
        for x in out:
            print(x)


if __name__ == "__main__":
    main()
