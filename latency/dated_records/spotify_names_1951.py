"""Reproduce four Spotify market renames from frozen local receipts on December 1."""

import argparse
import gzip
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from .annual_signals import universe
from .recorder import entries
from .settlement_history import versions
from .spotify_gap_0832 import CATALOG, HOME, TWO_DAYS, audit_session, digest, stamp

OLD = 1796151059568750000
NEW = 1796154716094923000
STOP = 1796155500011772000
PAGE = Path(__file__).with_name("spotify-names-gamma-1951.json.gz")


def verify_history(paths, cids):
    """Count direct source snapshots, including ones that did not yield valid depth."""
    manifest = "".join(f"{p.name} {digest(p)}\n" for p in paths)
    assert (
        sha256(manifest.encode()).hexdigest()
        == "c57618c10d9ae184bb94374278b9047405ed26b1c140f7fc968541c5891bce03"
    )
    scopes = {}
    counts = {c: [0, 0] for c in cids}
    for path in paths:
        for kind, _, _, row in entries(path):
            if kind == "header":
                key = row["market_sha256"]
                if key not in scopes:
                    u = universe(HOME, row)
                    scopes[key] = {
                        u.tokens[t]["i"]: (m["condition_id"], side)
                        for m in u.markets
                        if m["condition_id"] in cids
                        for side, t in enumerate(m["tokens"])
                    }
                indexes = scopes[key]
            elif kind == "frame":
                for tag, index, *_ in row:
                    if index in indexes and tag in ("s", "m"):
                        cid, side = indexes[index]
                        counts[cid][side] += 1
    print("prior sealed segments and direct YES/NO snapshot counts", len(paths), counts)


def initial_prices(path, first):
    prices = {c: {} for c in first}
    for kind, now, _, row in entries(path):
        if kind == "header":
            scope = universe(HOME, row)
        if kind != "frame" or now not in first.values():
            continue
        for update in row:
            tag, index = update[:2]
            market = scope.markets[scope.market_index[index]]
            cid = market["condition_id"]
            if now != first.get(cid):
                continue
            if tag == "s":
                assert (
                    market["outcomes"][market["tokens"].index(scope.ids[index])]
                    == "Yes"
                )
                prices[cid]["YES ask"] = min(update[4], key=lambda x: Decimal(x[0]))
            if tag == "m":
                assert (
                    market["outcomes"][market["tokens"].index(scope.ids[index])] == "No"
                )
                prices[cid]["NO bid"] = update[3]
    return prices


def run(history):
    paths = sorted(
        p
        for p in (HOME / "segments").glob("*.jsonl.zst")
        if int(p.name.split(".")[0]) < STOP
    )
    batches = [
        [p for p in paths if lo <= int(p.stem.split(".")[0]) < hi]
        for lo, hi in ((OLD, NEW), (NEW, STOP))
    ]
    scopes = []
    for batch in batches:
        head = next(entries(batch[0]))[3]
        scopes.append({m["condition_id"]: m for m in universe(HOME, head).markets})
    before, after = scopes
    assert before.keys() == after.keys()
    renamed = sorted(cid for cid in before if before[cid] != after[cid])
    assert len(renamed) == 4
    roster = {
        m["condition_id"]: m
        for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
        if m["family"] == "spotify_wrapped"
    }
    old, new = (
        audit_session(
            [p.name.split(".")[0] for p in batch], roster, final_reason=reason
        )
        for batch, reason in zip(batches, ("catalog_changed", "rotate"), strict=True)
    )
    assert new.confirmed == STOP and set(new.first_yes) - set(old.first_yes) == set(
        renamed
    )
    print(
        "sealed session inputs SHA256",
        sha256(
            "".join(
                f"{p.name} {digest(p)}\n"
                for p in [CATALOG, PAGE, *batches[0], *batches[1]]
            ).encode()
        ).hexdigest(),
    )
    print("unchanged CIDs", len(before), "registrations", len(roster))
    print(
        "last / first wire / lost ns",
        stamp(old.confirmed),
        stamp(new.first_wire),
        new.first_wire - old.confirmed,
    )
    page = json.loads(gzip.decompress(PAGE.read_bytes()))
    prior = next(
        r
        for r in versions(HOME.parent, "117784", changes_only=False)
        if r["received_ms"] == 1796150962251
    )
    print(
        "Gamma previous direct",
        stamp(prior["received_ms"] * 10**6),
        prior["response_sha256"],
    )
    print("Gamma new list", stamp(page["received_ms"] * 10**6), page["response_sha256"])
    print("event closed", page["event"]["closed"])
    prices = initial_prices(batches[1][0], {c: new.first_yes[c] for c in renamed})
    for cid in renamed:
        a, b = before[cid], after[cid]
        assert {k for k in a if a[k] != b[k]} == {"slug"}
        prev, live = (
            next(m for m in event["markets"] if m["conditionId"] == cid)
            for event in (prior["event"], page["event"])
        )
        assert prev["slug"] == a["slug"] and live["slug"] == b["slug"]
        assert (
            json.loads(live["clobTokenIds"])
            == json.loads(prev["clobTokenIds"])
            == a["tokens"]
        )
        assert not live["closed"] and live["acceptingOrders"]
        assert new.first_yes[cid] == new.first_no[cid] and cid not in old.first_yes
        print(
            a["slug"],
            "->",
            b["slug"],
            cid,
            *a["tokens"],
            stamp(new.first_yes[cid]),
            stamp(new.known_since[cid]),
            "YES ask",
            prices[cid]["YES ask"],
            "NO bid",
            prices[cid]["NO bid"],
        )
    for role in ("headline", "side"):
        ids = {c for c, m in roster.items() if m["role"] == role}
        print(
            role,
            len(ids),
            "valid before and after",
            len(ids & old.known_since.keys() & old.first_no.keys()),
            len(ids & new.known_since.keys() & new.first_no.keys()),
        )
    print(
        "first possible 48h",
        stamp(
            min(
                max(v, new.first_no[c])
                for c, v in new.known_since.items()
                if c in new.first_no
            )
            + TWO_DAYS
        ),
        "cutoff",
        stamp(new.confirmed),
    )
    if history:
        verify_history([p for p in paths if int(p.name.split(".")[0]) < NEW], renamed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--all-before", action="store_true", help="scan every earlier sealed raw frame"
    )
    run(parser.parse_args().all_before)
