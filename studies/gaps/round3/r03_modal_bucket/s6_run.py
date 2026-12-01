"""Step 6: variants, tuning, freezing, report. Usage: s6_run.py tune | report | weather (see NOTES_IMPL.md)."""
import csv, json, sys, time, collections
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lib import *
from engine import *
from stats_lib import *

OUT = HERE / "out"
COLS = ["period", "group", "variant", "family", "event", "cluster", "P", "T", "H", "leg", "n_at_T", "hist_missing", "modal_title", "modal_print", "status",
        "leg_no", "bought_title", "side", "print", "base", "cost", "fee", "shares", "stake", "closed_before_T", "payout", "net_leg", "net_ladder"]


def run(ctx, period, group, vis, **kw):
    res = {}
    for vi in vis:
        rows = [decide(ctx, r, vi, **kw) for r in ctx.ladders(period, group)]
        capital(ctx, rows)
        res[vi] = rows
    return res


def flat(period, group, tag, res, with_outcome):
    out = []
    for vi, rows in res.items():
        for r in rows:
            base = {"period": period, "group": group, "variant": tag + vname(vi), "family": r["family"], "event": r["event"], "cluster": cluster(r),
                    "P": r["P"], "T": r["T"], "H": r["H"], "leg": r["leg"], "n_at_T": r["n_at_T"], "hist_missing": r["hist_missing"],
                    "modal_title": r["modal_title"], "modal_print": r["modal_print"], "status": r["status"]}
            if r["status"] in ("placed", "unsettled"):
                for i, lg in enumerate(r["legs"]):
                    d = dict(base); d.update({"leg_no": i + 1, "bought_title": lg["title"], "side": lg["side"], "print": lg["print"], "base": round(lg["base"], 5),
                                              "cost": round(lg["cost"], 5), "fee": round(lg["fee"], 6), "shares": round(lg["shares"], 4), "stake": lg["stake"],
                                              "closed_before_T": lg.get("closed_before_T", "")})
                    if with_outcome:
                        d["payout"] = lg.get("payout", ""); d["net_leg"] = round(lg.get("net", 0), 4) if lg.get("payout", "") != "" else ""
                        d["net_ladder"] = round(r["net"], 4) if r.get("net") is not None else ""
                    out.append(d)
            else:
                out.append(base)
    return out


def write(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, COLS); w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLS})


def statuses(res):
    return {vi: dict(collections.Counter(r["status"] for r in rows)) for vi, rows in res.items()}


def table(period, group, res, label):
    L = []
    for vi, rows in res.items():
        s = summary(rows)
        L.append({"period": period, "group": group, "set": label, "variant": vname(vi), **s})
    return L


def main():
    mode = sys.argv[1]
    ctx = Ctx()
    if mode == "tune":
        period = "tune"
        res = run(ctx, period, "main", range(8))
        write(OUT / "entries_tune_main.csv", flat(period, "main", "", res, False))   # entries first, outcomes after
        print("entries written", time.strftime("%H:%M:%S", time.gmtime()), flush=True)
        for vi in res:
            outcomes(ctx, res[vi])
        write(OUT / "orders_tune_main.csv", flat(period, "main", "", res, True))
        tb = table(period, "main", res, "main")
        with open(OUT / "tune_variants.csv", "w", newline="") as f:
            w = csv.DictWriter(f, list(tb[0].keys())); w.writeheader(); w.writerows(tb)
        for t in tb:
            print(t["variant"], t["n"], t["clusters"], round(t["D1"], 4) if t["n"] else None, flush=True)
        cand = [(t["D1"], -i) for i, t in enumerate(tb) if t["n"] > 0]
        if not cand:
            print("NO TUNE LADDER PLACED IN ANY VARIANT"); json.dump({"selected": None}, open(OUT / "tune_selected.json", "w")); return
        best = max(cand); sel = -best[1]
        now = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
        json.dump({"selected": sel, "variant": vname(sel), "tune_D1": best[0], "frozen_at": now}, open(OUT / "tune_selected.json", "w"))
        print("SELECTED", vname(sel), best[0], now)
        print(statuses(res))
    elif mode in ("report", "weather"):
        sel = json.load(open(OUT / "tune_selected.json"))
        assert sel["selected"] is not None
        si = sel["selected"]
        print("selected", sel)
        raise SystemExit("report mode is implemented in s7_report.py")


if __name__ == "__main__":
    main()
