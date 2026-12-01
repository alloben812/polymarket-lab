"""Step 10: markdown tables from out/*.csv for results.md (no new numbers except hit rates, tune cuts and cluster dates)."""
import csv, json, sys, collections, datetime as dt
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE / "out"


def rd(f):
    p = OUT / f
    return list(csv.DictReader(open(p))) if p.exists() else []


def f3(x, nd=3):
    try:
        return f"{float(x):.{nd}f}"
    except (TypeError, ValueError):
        return str(x)


def md(rows, cols, nd=3, names=None):
    L = ["| " + " | ".join(names or cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        L.append("| " + " | ".join(f3(r.get(c, ""), nd) if c in ("D1", "D2", "total", "D3_no_family", "D3_no_top3", "mean", "share", "gap") else str(r.get(c, "")) for c in cols) + " |")
    return "\n".join(L)


def main():
    o = []
    o.append("## Variants, tune period (economics + counters pooled, c = 0.01)\n")
    o.append(md(rd("tune_variants.csv"), ["variant", "n", "clusters", "D1", "D2", "total", "D3_no_family", "D3_no_top3", "fam_removed"]))
    o.append("\n## Variants, report period (economics + counters pooled, c = 0.01)\n")
    o.append(md(rd("report_variants.csv"), ["variant", "n", "clusters", "D1", "D2", "total", "D3_no_family", "D3_no_top3", "fam_removed"]))
    o.append("\n## Selected variant, report period: cuts\n")
    o.append(md(rd("report_cuts.csv"), ["cut", "n", "clusters", "D1", "D2", "total", "D3_no_family", "D3_no_top3"]))
    o.append("\n## Selected variant, report period: rule variants\n")
    o.append(md(rd("report_alternatives.csv"), ["set", "n", "clusters", "D1", "D2", "total", "D3_no_family", "D3_no_top3", "statuses"]))
    o.append("\n## Status counts by variant, report period\n")
    st = rd("report_statuses.csv")
    cols = ["variant", "placed", "n_lt3", "out_of_band", "not_live", "liveness_na", "legB_unparsed", "no_neighbour", "capital", "unsettled"]
    o.append(md([{c: (r.get(c) or "0") for c in cols} for r in st], cols))
    # hit rate
    hr = rd("report_modal_hits.csv")
    by = collections.defaultdict(list)
    for r in hr:
        by[r["family"]].append(r); by["all"].append(r)
    rows = []
    for k, v in sorted(by.items()):
        rows.append({"set": k, "ladders": len(v), "modal_wins": f3(sum(float(x["yes_payout"]) for x in v) / len(v)), "mean_modal_print": f3(sum(float(x["modal_print"]) for x in v) / len(v))})
    o.append("\n## Modal bucket hit rate vs mean print (report, selected H, ladders with >= 3 buckets at T)\n")
    o.append(md(rows, ["set", "ladders", "modal_wins", "mean_modal_print"]))
    orders = [r for r in rd("orders_report_main.csv") if r["variant"].startswith("v4") and r["status"] == "placed"]
    if orders:
        o.append(f"\nplaced ladders of the selected variant: {len(orders)}; modal bucket won (No lost) in {sum(1 for r in orders if float(r['payout']) == 0)}; mean modal print {sum(float(r['print']) for r in orders)/len(orders):.4f}; mean cost per No share {sum(float(r['cost']) for r in orders)/len(orders):.4f}\n")
    di = json.load(open(OUT / "report_decision_inputs.json"))
    o.append("\n```\n" + json.dumps(di, indent=1) + "\n```\n")
    o.append("\n## Control (weather-temp, selected variant)\n")
    o.append(md(rd("control_weather.csv"), ["period", "n", "clusters", "D1", "D2", "total", "D3_no_family", "D3_no_top3", "statuses"]))
    o.append("\n## Top 3 clusters\n")
    for c, v in di["D3_top3"]:
        fam, h = c.split("|")
        o.append(f"- {c}: {dt.datetime.fromtimestamp(int(h)*3600, dt.timezone.utc):%Y-%m-%d %H}:00 UTC, total {v}")
    if (OUT / "audit_summary.json").exists():
        o.append("\n## Book audit\n```\n" + open(OUT / "audit_summary.json").read() + "\n```\n")
    (OUT / "tables.md").write_text("\n".join(o) + "\n")
    print("\n".join(o))


if __name__ == "__main__":
    main()
