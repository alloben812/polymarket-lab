"""Verify the family-tag receipts for the registered League of Legends season."""

from contextlib import closing
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from .mlb_october_tagged import readonly
from .part_b import OUT, best, dig
from .preflight import REVISION


def report():
    start = datetime(2026, 10, 1)
    end = datetime(2026, 11, 11)
    plan = {}
    for offset in range((end - start) // timedelta(hours=1)):
        when = start + timedelta(hours=offset)
        plan[when.strftime("%Y-%m-%dT%H")] = (
            ["lol", "mlb"] if when.date() < date(2026, 11, 1) else ["lol"]
        )
    first = next(iter(plan))
    with closing(readonly(OUT / "coverage.sqlite")) as db:
        rows = db.execute("SELECT * FROM ranked ORDER BY hour").fetchall()
        if [r["hour"] for r in rows] != list(plan) or len(rows) != 984:
            raise ValueError("The ranked hours differ from the registered season")
        ranking = best(db, plan.items())["lol"]
    receipts = []
    bundle = sha256()
    for row in rows:
        hour = row["hour"]
        doc = json.loads(row["doc"])
        tags = ["league-of-legends"]
        if "mlb" in plan[hour]:
            tags = ["baseball", "league-of-legends", "mlb"]
        if (
            row["status"] != "ok"
            or doc["hour"] != hour
            or doc["active"] != plan[hour]
            or doc["revision"] != REVISION
            or doc.get("scope", "archive_family_tags") != "archive_family_tags"
            or doc["proof"]["declared_candidate_tags"] != tags
        ):
            raise ValueError(f"Unexpected receipt for {hour}")
        bundle.update(
            bytes.fromhex(row["digest"])
        )  # best() checked the individual hashes.
        receipts.append(doc)
    if (
        bundle.hexdigest()
        != "ee46973f56a33ed3152694c6aca7d730dbe0daff07993573ddac8bfcb9ba6a91"
    ):
        raise ValueError("Tagged receipts changed")

    # Both sports had the same saved all-category checkpoint at their tag completions.
    snapshot = (
        Path(__file__)
        .with_name("mlb-october-full-scan-at-tag-completion.json")
        .read_bytes()
    )
    if (
        sha256(snapshot).hexdigest()
        != "889a4d0b7b2a54e963ca957eb34a9205c9926fea4dc7ec134871314b23f8f5ea"
    ):
        raise ValueError("The all-category checkpoint changed")
    control = json.loads(snapshot)["families"]["lol"]
    with closing(readonly(OUT / "all-trades" / "coverage.sqlite")) as db:
        row = db.execute("SELECT * FROM ranked WHERE hour=?", (first,)).fetchone()
    full = json.loads(row["doc"])
    tagged = receipts[0]
    if (
        row["status"] != "ok"
        or dig(row["doc"]) != row["digest"]
        or full["scope"] != "all_archive_trades"
        or full["revision"] != REVISION
        or full["hour"] != first
        or full["proof"]["manifest_sha256"] != tagged["proof"]["manifest_sha256"]
        or sum(full["trade_rows"].values()) != full["proof"]["archive_trade_rows"]
        or full["trade_rows"]["lol"] != tagged["trade_rows"]["lol"]
        or full["usd"]["lol"] != tagged["usd"]["lol"]
        or control["top"]
        != [
            dict(
                hour=first,
                trades=full["trade_rows"]["lol"],
                turnover_usd=full["usd"]["lol"],
            )
        ]
    ):
        raise ValueError(
            "All-category receipt differs from the first tagged hour or its checkpoint"
        )
    return dict(
        revision=REVISION,
        first=first,
        last=rows[-1]["hour"],
        tagged_receipts_sha256=bundle.hexdigest(),
        trades=sum(d["trade_rows"]["lol"] for d in receipts),
        turnover_usd=str(sum(Decimal(d["usd"]["lol"]) for d in receipts)),
        hours_without_lol_prints=[
            d["hour"] for d in receipts if not d["trade_rows"]["lol"]
        ],
        ranking=ranking,
        all_category_at_checkpoint=control,
        all_category_receipt_sha256=row["digest"],
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True))
