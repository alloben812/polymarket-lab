"""Verify the four signal markets in hour 97 against the frozen tape and Gamma receipts."""

import csv
import gzip
import json
from collections import defaultdict
from hashlib import sha256
from math import isclose
from pathlib import Path

from ..catalog import resolved
from ..report import DATA, LIST_SHA, SOURCE, measure, ruling_diagnostics
from .hours_21_23 import primary
from .hours_59_60 import hour_details
from .hours_68_76 import checkpoint

PREFIX = {
    96: "ce31fa7c96b11d065253acef043ef6d4f5e0230af61bec112d5265b1795afed5",
    97: "f1320c36d8c69bade65fa579d5f73c77c5c33d2b03cf9955a956fb233c3254a2",
}
HOUR_SHA = "ac0e7840ff258c90373dc77913b040544cad4a36e80c46da829539067e7a148b"
GAMMA = Path(__file__).with_name("hour-97-gamma.json.gz")


def report():
    root = DATA / "round1_fade"
    frozen = (SOURCE / "fresh_hours.txt").read_bytes()
    assert sha256(frozen).hexdigest() == LIST_SHA
    order = frozen.decode().splitlines()
    prefix = sha256()
    hours = []
    for n, hour in enumerate(order[:97], 1):
        raw = (root / "hours" / (hour + ".json")).read_bytes()
        digest = sha256(raw)
        prefix.update(digest.digest())
        row = json.loads(raw)
        assert row["hour"] == hour and row["index"] == n - 1 and row["status"] == "ok"
        assert row["catalog_complete"] and row["fresh_registered"]
        if n in PREFIX:
            assert prefix.hexdigest() == PREFIX[n]
        hours.append(row)
    assert digest.hexdigest() == HOUR_SHA and hour == "2026-10-30T19"
    current = hours[-1]
    provenance = current["provenance"]
    assert not current["prior_read_sources"] and current["fresh_global"] is None
    assert all(
        set(prior["provenance"]["files"]).isdisjoint(provenance["files"])
        for prior in hours[:-1]
    )
    ranges = (root / "evidence" / provenance["range_receipt"]).read_bytes().splitlines()
    manifest = sorted({tuple(json.loads(line)) for line in ranges})
    assert len(manifest) == provenance["verified_ranges"]
    assert (
        sha256(json.dumps(manifest).encode()).hexdigest()
        == provenance["range_manifest_sha256"]
    )
    receipt = dict(hour=hour, position=97, sha256=HOUR_SHA)
    detail = hour_details(receipt)
    gamma_raw = gzip.decompress(GAMMA.read_bytes())
    assert (
        sha256(gamma_raw).hexdigest() == current["catalog_proof"]["gamma_inputs_sha256"]
    )
    gamma = json.loads(gamma_raw)
    assert set(gamma) == set(current["markets"] + current["in_sample_markets"])
    catalog_file = root / "catalog" / (detail["catalog_sha256"] + ".csv")
    with catalog_file.open() as stream:
        catalog = {m["cid"]: m for m in csv.DictReader(stream)}
    by_cid = defaultdict(list)
    for r in current["events"]:
        by_cid[r["market_id"]].append(r)
    markets = {}
    for cid, events in sorted(by_cid.items()):
        m = catalog[cid]
        expected = dict(
            cid=cid,
            slug=m["slug"],
            match_id=m["event"],
            tokens=[m["token0"], m["token1"]],
        )
        winner, status = resolved(gamma[cid], expected)
        assert status == "verified_closed_binary" and all(
            r["winner"] == winner for r in events
        )
        markets[m["slug"]] = dict(
            cid=cid,
            winner=["Yes", "No"][winner],
            fee_rate=m["fee_rate"],
            five_second_signals=len({r["t0_ms"] for r in events if r["delay_s"] == 5}),
            thirty_second_signals=len(
                {r["t0_ms"] for r in events if r["delay_s"] == 30}
            ),
            outcome_prices=gamma[cid]["outcomePrices"],
        )
    core = [r for r in current["events"] if r["delay_s"] == 5 and r["stake_usd"] == 50]
    for r in core:
        assert (
            r["filled"]
            and r["alive"]
            and r["entry_attempted"]
            and r["bbo_match"]
            and r["bbo_checked"]
        )
        assert isclose(r["shares"] * r["average_price"], r["cost"])
        assert isclose(
            (r["side"] == r["winner"]) * r["shares"] - r["cost"] - r["fee"], r["v_hold"]
        )
    sample = {}
    for n in PREFIX:
        selected = hours[:n]
        control, original = ruling_diagnostics(selected, order)
        sample[n] = dict(
            main=checkpoint(selected, order), excluding_prior=control, original=original
        )
    source = [
        r
        for r in current["events"]
        if r["delay_s"] == 30
        and r["stake_usd"] == 50
        and r["entry_attempted"]
        and r["alive"]
    ]
    return dict(
        prefix_sha256=PREFIX,
        receipt_sha256=HOUR_SHA,
        sealed_utc=current["closed_utc"],
        gamma_sha256=sha256(gamma_raw).hexdigest(),
        gamma_markets=len(gamma),
        verified_ranges=len(manifest),
        range_manifest_sha256=provenance["range_manifest_sha256"],
        catalog_sha256=detail["catalog_sha256"],
        shared_archive_hours_with_previous=[],
        prior_read_sources=current["prior_read_sources"],
        markets=markets,
        new_main=detail["primary"],
        new_original=primary([current], "in_sample_")[0],
        fills=detail["fills"],
        entry_quote_sources=[
            dict(
                market_id=r["market_id"],
                side=r["side"],
                t0_ms=r["t0_ms"],
                stored_token=r["stored_token"],
                stored_token_source=r["stored_token_source"],
                order_ms=r["t0_ms"] + (r["delay_s"] + 1) * 1000,
            )
            for r in core
        ],
        new_thirty_seconds_50=measure(source),
        checkpoints=sample,
    )


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2))
