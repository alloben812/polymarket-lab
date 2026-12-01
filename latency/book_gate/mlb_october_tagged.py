"""Check the 744 MLB family-tag hour receipts and the published first all-category hour."""

from collections import Counter
from contextlib import closing
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3

from .part_b import OUT, best, dig
from .preflight import REVISION


def readonly(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")
    return db


def report():
    start = datetime(2026, 10, 1, tzinfo=UTC)
    expected = [
        (start + timedelta(hours=n)).strftime("%Y-%m-%dT%H") for n in range(31 * 24)
    ]
    with closing(readonly(OUT / "coverage.sqlite")) as db:
        rows = db.execute(
            "SELECT * FROM ranked WHERE hour BETWEEN ? AND ? ORDER BY hour",
            (expected[0], expected[-1]),
        ).fetchall()
        if [r["hour"] for r in rows] != expected:
            raise ValueError("October hour sequence is incomplete")
        ranking = best(db, [(h, ["mlb"]) for h in expected])["mlb"]

    receipts, shapes, bundle = [], Counter(), sha256()
    for r in rows:
        o = json.loads(r["doc"])
        if (
            r["status"] != "ok"
            or r["digest"] != dig(r["doc"])
            or o["hour"] != r["hour"]
            or o["revision"] != REVISION
            or "mlb" not in o["active"]
            or o.get("scope", "archive_family_tags") != "archive_family_tags"
            or o["proof"]["declared_candidate_tags"]
            != ["baseball", "league-of-legends", "mlb"]
        ):
            raise ValueError(f"Unverified family-tag hour {r['hour']}")
        shapes[o.get("scope", "legacy_without_scope")] += 1
        bundle.update(bytes.fromhex(r["digest"]))
        receipts.append(o)
    if (
        bundle.hexdigest()
        != "dec2a398c9ce1d517af15907a2baf672f42afc4d1894633122d6171f80bb56ef"
    ):
        raise ValueError("October receipt sequence changed")
    first = expected[0]
    with closing(readonly(OUT / "all-trades" / "coverage.sqlite")) as db:
        row = db.execute("SELECT * FROM ranked WHERE hour=?", (first,)).fetchone()
    full = json.loads(row["doc"])
    if (
        row["status"] != "ok"
        or dig(row["doc"]) != row["digest"]
        or full["hour"] != first
        or full["scope"] != "all_archive_trades"
        or full["revision"] != REVISION
        or full["proof"]["manifest_sha256"] != receipts[0]["proof"]["manifest_sha256"]
        or sum(full["trade_rows"].values()) != full["proof"]["archive_trade_rows"]
    ):
        raise ValueError("All-category control does not match the manifest")
    snapshot = (
        Path(__file__)
        .with_name("mlb-october-full-scan-at-tag-completion.json")
        .read_bytes()
    )
    if (
        sha256(snapshot).hexdigest()
        != "889a4d0b7b2a54e963ca957eb34a9205c9926fea4dc7ec134871314b23f8f5ea"
    ):
        raise ValueError("All-category progress snapshot changed")
    control = json.loads(snapshot)["families"]["mlb"]
    if (
        control["scope"] != full["scope"]
        or control["hours_read"] != 1
        or control["top"]
        != [
            dict(
                hour=first,
                turnover_usd=full["usd"]["mlb"],
                trades=full["trade_rows"]["mlb"],
            )
        ]
        or control["unresolved_candidate_usd"] != full["usd"]["unknown"]
    ):
        raise ValueError("All-category snapshot differs from first hour")
    return dict(
        revision=REVISION,
        first_utc=first,
        last_utc=expected[-1],
        ordered_receipt_sha256=bundle.hexdigest(),
        schema_counts=dict(shapes),
        hours_with_mlb_prints=sum(o["trade_rows"]["mlb"] > 0 for o in receipts),
        mlb_prints=sum(o["trade_rows"]["mlb"] for o in receipts),
        mlb_turnover_usd=str(sum(Decimal(o["usd"]["mlb"]) for o in receipts)),
        ranking=ranking,
        all_category_hours_at_checkpoint=dict(
            read=control["hours_read"], pending=control["hours_pending"]
        ),
        first_hour_control=dict(
            hour=first,
            receipt_sha256=row["digest"],
            categories=len(full["proof"]["categories"]),
            published_prints=full["proof"]["archive_trade_rows"],
            trade_rows=full["trade_rows"],
            turnover_usd=full["usd"],
            tagged_mlb_prints=receipts[0]["trade_rows"]["mlb"],
            tagged_mlb_usd=receipts[0]["usd"]["mlb"],
        ),
    )


if __name__ == "__main__":
    print(json.dumps(report(), indent=2))
