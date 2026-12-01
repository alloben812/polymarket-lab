"""Reconcile football hours 59 and 60, their match times and available entry depth."""

import csv
from hashlib import sha256
import json

from ..report import DATA, deciding_orders, qualifying_orders, match_phase
from .hours_21_23 import audit, primary
from .hours_50_58 import PREFIX58

PREFIX60 = "5af5f5057a2ecc7769de3f6897b3106be87699ddad7d962008657899523b1e23"


def hour_details(receipt):
    root = DATA / "round1_fade"
    raw = (root / "hours" / (receipt["hour"] + ".json")).read_bytes()
    if sha256(raw).hexdigest() != receipt["sha256"]:
        raise ValueError("Changed hour receipt")
    h = json.loads(raw)
    catalog = (root / "catalog" / (h["catalog_sha256"] + ".csv")).read_bytes()
    if sha256(catalog).hexdigest() != h["catalog_sha256"]:
        raise ValueError("Changed catalog")
    markets = {m["cid"]: m for m in csv.DictReader(catalog.decode().splitlines())}
    starts = {m["match_id"]: m["start_ms"] for m in h["matches"]}
    fills = []
    for r in deciding_orders(
        qualifying_orders(h["events"], set(h["missing_outcomes"]))
    ):
        if not r["filled"]:
            continue
        market = markets[r["market_id"]]
        if (
            r["start_ms"] != starts[r["match_id"]]
            or market["event"] != r["match_id"]
            or market["outcome0"] != "Yes"
            or r["winner"] not in (0, 1)
        ):
            raise ValueError("Unverified game or binary outcome")
        fills.append(
            dict(
                market=market["slug"],
                bought="Yes" if r["side"] == 0 else "No",
                winner="Yes" if r["winner"] == 0 else "No",
                phase=match_phase(r),
                since_start_ms=r["t0_ms"] - r["start_ms"],
                **{
                    k: r[k]
                    for k in (
                        "market_id",
                        "match_id",
                        "start_ms",
                        "t0_ms",
                        "confirmation_ms",
                        "shares",
                        "cost",
                        "fee",
                        "best_ask",
                        "average_price",
                        "v_hold",
                        "v_exit10",
                    )
                },
            )
        )
    return dict(
        position=receipt["position"],
        catalog_sha256=h["catalog_sha256"],
        prior_read_sources=h["prior_read_sources"],
        primary=primary([h], "")[0],
        fills=sorted(fills, key=lambda r: r["t0_ms"]),
    )


def report():
    result = audit(previous=58, previous_sha=PREFIX58, through=60, through_sha=PREFIX60)
    result["added_hours"] = [hour_details(r) for r in result["receipts"]]
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, ensure_ascii=False, sort_keys=True))
