"""Verify the football sample after hour 58 and identify its five primary purchases."""

import csv
from hashlib import sha256
import json

from ..report import DATA, deciding_orders, qualifying_orders
from .hours_21_23 import audit
from .hours_45_49 import PREFIX49


PREFIX58 = "d6cedc21d2455722c0a36223cacf9be86800b34ed973384faebb027caf4b10f6"


def report():
    result = audit(previous=49, previous_sha=PREFIX49, through=58, through_sha=PREFIX58)
    root = DATA / "round1_fade"
    receipts = result["receipts"]
    if any(any(r["scenario_rows"]) for r in receipts[:-1]):
        raise ValueError("Unexpected events before hour 58")
    final = receipts[-1]
    raw = (root / "hours" / (final["hour"] + ".json")).read_bytes()
    if sha256(raw).hexdigest() != final["sha256"]:
        raise ValueError("Hour 58 changed after the prefix check")
    hour = json.loads(raw)
    roster = (root / "catalog" / (hour["catalog_sha256"] + ".csv")).read_bytes()
    if sha256(roster).hexdigest() != hour["catalog_sha256"]:
        raise ValueError("Unexpected market roster")
    contracts = {r["cid"]: r for r in csv.DictReader(roster.decode().splitlines())}
    fills = []
    for row in deciding_orders(
        qualifying_orders(hour["events"], set(hour["missing_outcomes"]))
    ):
        if not row["filled"]:
            continue
        market = contracts[row["market_id"]]
        if (
            market["event"] != row["match_id"]
            or market["outcome0"] != "Yes"
            or row["winner"] not in (0, 1)
        ):
            raise ValueError("Unverified market or outcome")
        fills.append(
            dict(
                market=market["slug"],
                bought="Yes" if row["side"] == 0 else "No",
                winning_outcome="Yes" if row["winner"] == 0 else "No",
                **{
                    k: row[k]
                    for k in (
                        "market_id",
                        "match_id",
                        "t0_ms",
                        "best_ask",
                        "average_price",
                        "shares",
                        "cost",
                        "fee",
                        "bbo_checked",
                        "bbo_match",
                        "v_hold",
                        "v_exit10",
                    )
                },
            )
        )
    result["hour_58"] = dict(
        prior_read_sources=hour["prior_read_sources"],
        fills=sorted(fills, key=lambda r: r["t0_ms"]),
    )
    return result


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
