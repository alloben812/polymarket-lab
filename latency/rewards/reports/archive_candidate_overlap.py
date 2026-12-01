"""Compare the 142 archived candidate CIDs with one sealed C12 map, entirely offline."""

import argparse
from collections import Counter
import csv
from decimal import Decimal
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess

from ..listing_overlap import DIGEST, TABLE
from ..protocol_report import PROTOCOL, iso


RANK = "gross_daily_per_collateral_dollar_over_window"


def agreement(histogram, fields, expected, seen):
    compared = matched = 0
    for x in histogram:
        if all(x.get(field) is not None for field in fields):
            compared += x["minutes"]
            if tuple(Decimal(str(x[field])) for field in fields) == expected:
                matched += x["minutes"]
    if not seen:
        state = "not_seen"
    elif compared != seen:
        state = "missing_data"
    elif matched == seen:
        state = "all"
    elif matched:
        state = "some"
    else:
        state = "none"
    return dict(state=state, matched_minutes=matched, compared_minutes=compared)


def compare(path):
    csv_bytes = subprocess.check_output(
        ["git", "show", TABLE], cwd=Path(__file__).resolve().parent
    )
    if sha256(csv_bytes).hexdigest() != DIGEST:
        raise ValueError("Archived candidate CSV changed")
    archive = list(csv.DictReader(io.StringIO(csv_bytes.decode())))
    if len(archive) != 142 or len({r["condition_id"] for r in archive}) != 142:
        raise ValueError("Expected 142 distinct archived CIDs")
    raw = path.read_bytes()
    doc = json.loads(raw)
    markets = {r["condition_id"]: r for r in doc["markets"]}
    if doc["protocol_sha256"] != PROTOCOL or len(markets) != len(doc["markets"]):
        raise ValueError("Unexpected map protocol or duplicate market")
    ranked = sorted(
        (c for c, r in markets.items() if r[RANK] is not None),
        key=lambda c: (-markets[c][RANK], c),
    )
    ranks = {cid: i for i, cid in enumerate(ranked, 1)}
    if ranked[:20] != doc["top20"]:
        raise ValueError("Recorded top 20 differs from per-collateral ranking")

    by_cid = {}
    for archived in archive:
        cid = archived["condition_id"]
        market = markets.get(cid, {})
        seen = market.get("seen", 0)
        affordable = market.get("affordable_valid", 0)
        if not (0 <= affordable <= seen) or bool(affordable) != (cid in ranks):
            raise ValueError(f"Affordable minutes disagree with rank for {cid}")
        hist = market.get("rate_minimum_band_cents") or []
        if hist and sum(x["minutes"] for x in hist) != seen:
            raise ValueError(
                f"Configuration histogram disagrees with observations for {cid}"
            )
        rate = Decimal(archived["pool_usd_day_30_nov"])
        minimum = Decimal(archived["min_size_shares"])
        by_cid[cid] = dict(
            question=archived["question"],
            seen_minutes=seen,
            affordable_minutes=affordable,
            local_rank=ranks.get(cid),
            archive_usd_per_day=str(rate),
            archive_minimum_shares=str(minimum),
            rate=agreement(hist, ("rate",), (rate,), seen),
            minimum=agreement(hist, ("minimum",), (minimum,), seen),
            both=agreement(hist, ("rate", "minimum"), (rate, minimum), seen),
        )
    summary = dict(
        archive_markets=len(by_cid),
        local_map_markets=len(markets),
        local_rankable=len(ranks),
        archive_seen=sum(r["seen_minutes"] > 0 for r in by_cid.values()),
        archive_rankable=sum(r["local_rank"] is not None for r in by_cid.values()),
        archive_in_local_top20=[
            dict(rank=ranks[c], condition_id=c, question=by_cid[c]["question"])
            for c in ranked[:20]
            if c in by_cid
        ],
        parameter_agreement={
            key: dict(Counter(r[key]["state"] for r in by_cid.values()))
            for key in ("rate", "minimum", "both")
        },
    )
    return dict(
        archive_source=TABLE,
        archive_sha256=DIGEST,
        report_sha256=sha256(raw).hexdigest(),
        start_utc=iso(doc["start"]),
        end_exclusive_utc=iso(doc["end_exclusive"]),
        minutes=doc["end_exclusive"] - doc["start"],
        closed_universe_minutes=doc["closed_universe_minutes"],
        public_trade_minutes=doc["complete_public_trade_minutes"],
        summary=summary,
        by_cid=by_cid,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "map", nargs="?", type=Path, default=Path(__file__).with_name("live-24h.json")
    )
    p.add_argument(
        "--summary", action="store_true", help="Omit the 142 per-market rows"
    )
    args = p.parse_args()
    result = compare(args.map)
    if args.summary:
        del result["by_cid"]
    print(json.dumps(result, ensure_ascii=False, indent=2))
