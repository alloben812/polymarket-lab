"""Reconcile the three signal markets and both Hull entries in frozen hour 89."""

import csv
from hashlib import sha256
import json

from ..report import DATA
from .hour_84 import report as prior_read_report

PREFIX88 = "16af5006efd3affe97af3935d2144b4c5ab20ceab467cac5b38efcc71e1d180b"
PREFIX89 = "741a73334c44c29552acbe279d3fd5cd2fbe8a05b7f37695034c9a948a62bb71"
HOUR_SHA = "e44e838c33ab7d13524cd99d59ab5059f2f0a70b1b28444b78d036f5bbc83802"


def report():
    result = prior_read_report(89, PREFIX88, PREFIX89, HOUR_SHA)
    receipt = result["receipt"]
    root = DATA / "round1_fade"
    raw = (root / "hours" / (receipt["hour"] + ".json")).read_bytes()
    catalog = (root / "catalog" / (receipt["catalog_sha256"] + ".csv")).read_bytes()
    if (
        sha256(raw).hexdigest() != HOUR_SHA
        or sha256(catalog).hexdigest() != receipt["catalog_sha256"]
    ):
        raise ValueError("Hour 89 or its catalog changed")
    markets = {r["cid"]: r for r in csv.DictReader(catalog.decode().splitlines())}
    signals = {}
    for row in json.loads(raw)["events"]:
        m = markets[row["market_id"]]
        if m["oos"] != "True" or m["in_sample"] != "False":
            raise ValueError("Unexpected signal market in the original match sample")
        if row["stake_usd"] == 50:
            signals.setdefault(m["slug"], []).append(
                dict(t0_ms=row["t0_ms"], delay_s=row["delay_s"], filled=row["filled"])
            )
    result["out_of_sample_signal_markets_at_50_usd"] = signals
    return result


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
