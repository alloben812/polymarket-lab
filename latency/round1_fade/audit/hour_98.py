"""Verify sealed football hour 98, its linked entries and the predeclared samples."""

import csv
import gzip
import json
from collections import Counter
from hashlib import sha256
from math import isclose
from pathlib import Path

from latency.book_gate.part_b_net import transfer_lock

from ..catalog import resolved
from ..report import (
    DATA,
    LIST_SHA,
    SOURCE,
    measure,
    previously_read,
    ruling_diagnostics,
)
from .hour_97 import PREFIX as PREVIOUS
from .hours_21_23 import primary
from .hours_59_60 import hour_details
from .hours_68_76 import checkpoint

HOUR = "2026-10-19T19"
HOUR_SHA = "667f8daccb09e81675fc74f1f82e4a43fa8d14bf52d602d004f21b5a63306adb"
PREFIX_98 = "affba81bcdf03b46427309f49c01c9dd472a441cd3baadf33c34130d8d970d5d"
GAMMA = Path(__file__).with_name("hour-98-gamma.json.gz")


def sources(root, row):
    proof = row["provenance"]
    lines = (root / "evidence" / proof["range_receipt"]).read_bytes().splitlines()
    ranges = sorted({tuple(json.loads(line)) for line in lines})
    assert len(ranges) == proof["verified_ranges"]
    assert (
        sha256(json.dumps(ranges).encode()).hexdigest()
        == proof["range_manifest_sha256"]
    )
    counts = Counter(item[0] for item in ranges)
    by_filename = {}
    for hour, files in proof["files"].items():
        manifest = json.loads((root / "manifests" / (hour + ".json")).read_bytes())
        assert (
            manifest["hour"] == hour
            and manifest["archive_revision"] == proof["archive"]
        )
        assert manifest["manifest_sha256"] == proof["manifests"][hour]
        assert [[f["file"], f["sha256"]] for f in manifest["files"]] == files
        by_filename.update({name: counts.pop(digest, 0) for name, digest in files})
    assert not counts
    return {"ranges_per_file": by_filename} | {
        k: proof[k]
        for k in (
            "archive",
            "files",
            "manifests",
            "range_receipt",
            "range_manifest_sha256",
            "verified_ranges",
        )
    }


def report():
    root = DATA / "round1_fade"
    frozen = (SOURCE / "fresh_hours.txt").read_bytes()
    assert sha256(frozen).hexdigest() == LIST_SHA
    order = frozen.decode().splitlines()
    prefix, hashes, hours = sha256(), {}, []
    for n, key in enumerate(order[:98], 1):
        raw = (root / "hours" / (key + ".json")).read_bytes()
        row = json.loads(raw)
        assert row["hour"] == key and row["index"] == n - 1 and row["status"] == "ok"
        assert row["fresh_registered"] and row["catalog_complete"]
        prefix.update(sha256(raw).digest())
        if n >= 97:
            hashes[n] = prefix.hexdigest()
        hours.append(row)
    assert key == HOUR and sha256(raw).hexdigest() == HOUR_SHA
    assert hashes == {97: PREVIOUS[97], 98: PREFIX_98}
    receipt = hour_details(dict(hour=HOUR, position=98, sha256=HOUR_SHA))
    archive = sources(root, row)
    shared = {}
    for old in hours[:-1]:
        common = set(old["provenance"]["files"]).intersection(archive["files"])
        if common:
            shared[old["hour"]] = sorted(common)
    gamma_raw = gzip.decompress(GAMMA.read_bytes())
    assert sha256(gamma_raw).hexdigest() == row["catalog_proof"]["gamma_inputs_sha256"]
    gamma = json.loads(gamma_raw)
    assert set(gamma) == set(row["markets"] + row["in_sample_markets"])
    catalog_path = root / "catalog" / (receipt["catalog_sha256"] + ".csv")
    with catalog_path.open() as stream:
        catalog = {m["cid"]: m for m in csv.DictReader(stream)}
    outcomes = {}
    for r in row["events"] + row["in_sample_events"]:
        cid = r["market_id"]
        if cid not in outcomes:
            market = catalog[cid]
            winner, status = resolved(
                gamma[cid],
                dict(
                    cid=cid,
                    slug=market["slug"],
                    match_id=market["event"],
                    tokens=[market["token0"], market["token1"]],
                ),
            )
            assert status == "verified_closed_binary"
            outcomes[cid] = dict(
                slug=market["slug"],
                winner=winner,
                gamma_fee_rate=gamma[cid]["fee_rate"],
                gamma_outcome_prices=gamma[cid]["outcomePrices"],
            )
        assert outcomes[cid]["winner"] == r["winner"]
    original_fills = [
        r
        for r in row["in_sample_events"]
        if r["delay_s"] == 5 and r["stake_usd"] == 50 and r["filled"]
    ]
    assert len(original_fills) == 1
    assert all(
        r["bbo_checked"] and r["bbo_match"] and r["alive"] and r["entry_attempted"]
        for r in original_fills
    )
    core = sorted(
        (r for r in row["events"] if r["delay_s"] == 5 and r["stake_usd"] == 50),
        key=lambda r: r["t0_ms"],
    )
    fills = receipt["fills"]
    assert len(core) == len(fills) == 2 and len({r["match_id"] for r in fills}) == 1
    assert len({r["market_id"] for r in fills}) == 2
    for r, f in zip(core, fills, strict=True):
        assert (r["market_id"], r["t0_ms"]) == (f["market_id"], f["t0_ms"])
        assert (
            r["filled"]
            and r["alive"]
            and r["entry_attempted"]
            and r["bbo_checked"]
            and r["bbo_match"]
        )
        assert isclose(r["shares"] * r["average_price"], r["cost"])
        assert isclose(
            (r["side"] == r["winner"]) * r["shares"] - r["cost"] - r["fee"], r["v_hold"]
        )
        cid = r["market_id"]
        f.update(
            order_ms=r["t0_ms"] + 6000,
            bbo_match=r["bbo_match"],
            stored_token=r["stored_token"],
            stored_token_source=r["stored_token_source"],
            exit_stored_token=r["exit_stored_token"],
            exit_stored_token_source=r["exit_stored_token_source"],
            gamma_outcome_prices=gamma[cid]["outcomePrices"],
            gamma_fee_rate=gamma[cid]["fee_rate"],
        )
    samples = {}
    for n in (97, 98):
        control, original = ruling_diagnostics(hours[:n], order)
        samples[n] = dict(
            main=checkpoint(hours[:n], order),
            excluding_prior=control,
            original=original,
        )
    return dict(
        hour=HOUR,
        sealed_utc=row["closed_utc"],
        hour_sha256=HOUR_SHA,
        prefix_sha256=hashes,
        catalog_sha256=receipt["catalog_sha256"],
        gamma_sha256=sha256(gamma_raw).hexdigest(),
        gamma_markets=len(gamma),
        archive=archive,
        shared_archive_hours=shared,
        in_frozen_prior_hours=HOUR in previously_read(),
        prior_read_sources=row["prior_read_sources"],
        market_counts={k: len(row[k]) for k in ("markets", "in_sample_markets")},
        new_main=receipt["primary"],
        new_original=primary([row], "in_sample_")[0],
        fills=fills,
        new_original_fills=original_fills,
        outcomes=outcomes,
        new_thirty_seconds_50=measure(
            [
                r
                for r in row["events"]
                if r["delay_s"] == 30
                and r["stake_usd"] == 50
                and r["alive"]
                and r["entry_attempted"]
            ]
        ),
        signal_markets_by_delay={
            d: len({r["market_id"] for r in row["events"] if r["delay_s"] == d})
            for d in (5, 30)
        },
        start_difference_ms=fills[1]["t0_ms"] - fills[0]["t0_ms"],
        samples=samples,
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        result = report()
    print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
