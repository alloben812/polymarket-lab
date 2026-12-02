"""Measure Spotify's first paired book after the December 2 13:10 UTC interruption."""

import argparse
import gzip
import json
from decimal import Decimal

from .recorder import Depth, entries
from .spotify_gap_0832 import (
    CATALOG,
    HOME,
    TWO_DAYS,
    audit_session,
    digest,
    path,
    stamp,
    universe,
)

OLD_START = "01796169561475626000"
OLD_END = "01796217000011905000"
NEW_START = "01796217024065945000"


def book_groups(name, scope):
    state = {}
    books = audit_session([name], scope, resume=state)
    tops = {}
    for kind, wall, _, row in entries(path(name)):
        if kind == "header":
            u = universe(HOME, row)
            sides = {
                u.tokens[m["tokens"][m["outcomes"].index("No")]]["i"]: cid
                for cid, m in scope.items()
            }
        if kind == "frame":
            for tag, index, *data in row:
                if tag == "m" and index in sides:
                    venue, bid, ask = data
                    tops[sides[index]] = (wall, venue, bid, ask)
    result = {}
    for role in ("headline", "side"):
        ids = {c for c, m in scope.items() if m["role"] == role}
        seen = ids & books.first_yes.keys() & books.first_no.keys()
        since = {
            c: max(books.known_since[c], books.first_no[c])
            for c in seen & books.known_since.keys()
        }
        matching, yes_liquid, no_liquid, both_liquid = 0, 0, 0, 0
        for c in since:
            depth = Depth(**state["depths"][c])
            yes = depth.levels()
            at, venue, bid, ask = tops[c]
            no_liquid += bool(bid and ask)
            if yes["bids"] and yes["asks"]:
                yes_liquid += 1
                both_liquid += bool(bid and ask)
                no = depth.levels(mirror=True)
                if bid and ask and at == depth.last_ns and venue == depth.venue_ms:
                    matching += all(
                        tuple(map(Decimal, obs)) == tuple(map(Decimal, no[side][0]))
                        for obs, side in [(bid, "bids"), (ask, "asks")]
                    )
        result[role] = dict(
            registered=len(ids),
            ever_paired=len(seen),
            valid_at_cutoff=len(since),
            first_yes_and_no_same_receipt=sum(
                books.first_yes[c] == books.first_no[c] for c in seen
            ),
            paired_on_first_wire=sum(
                max(books.first_yes[c], books.first_no[c]) == books.first_wire
                for c in seen
            ),
            first_pair=stamp(
                min(max(books.first_yes[c], books.first_no[c]) for c in seen)
            ),
            first_48h=stamp(min(since.values()) + TWO_DAYS),
            first_48h_ns=min(since.values()) + TWO_DAYS,
            latest_48h_for_current_pairs=stamp(max(since.values()) + TWO_DAYS),
            yes_with_bids_and_asks=yes_liquid,
            latest_direct_no_top_with_both_sides=no_liquid,
            latest_yes_and_direct_no_with_both_sides=both_liquid,
            same_receipt_two_sided_top_with_sizes=matching,
        )
    return dict(
        first_wire=stamp(books.first_wire), cutoff=stamp(books.confirmed), groups=result
    )


def receipt(old_start=OLD_START, old_end=OLD_END, new_start=NEW_START):
    scope = {
        m["condition_id"]: m
        for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
        if m["family"] == "spotify_wrapped"
    }
    prior = {
        kind: row
        for kind, _, _, row in entries(path(old_end))
        if kind in ("header", "end")
    }
    if prior["header"]["session"] != int(old_start):
        raise ValueError("Selected end belongs to another session")
    footer = prior["end"]
    previously = book_groups(old_start, scope)
    recovered = book_groups(new_start, scope)
    cutoff = footer["confirmed_ns"]
    markers = [
        json.loads(line) for line in (HOME / "gaps.jsonl").read_bytes().splitlines()
    ]
    start, end = [m for m in markers if m["since_ns"] == cutoff]
    if not (
        start["kind"] == "gap_start"
        and end["kind"] == "gap_end"
        and not start["planned"]
        and end["reason"] == start["reason"] == footer["reason"]
        and stamp(end["end_ns"]) == recovered["first_wire"]
    ):
        raise ValueError("Gap markers disagree with the two sealed sessions")
    return {
        "last_confirmed": stamp(cutoff),
        "detected": stamp(start["detected_ns"]),
        "gap_ns": end["end_ns"] - cutoff,
        "reason": start["reason"],
        "previous_first_segment": previously,
        "new_first_segment": recovered,
        "first_48h_shift_ns": {
            k: recovered["groups"][k]["first_48h_ns"]
            - previously["groups"][k]["first_48h_ns"]
            for k in previously["groups"]
        },
        "sha256": {
            p.name: digest(p)
            for p in (CATALOG, path(old_start), path(old_end), path(new_start))
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--segments",
        nargs=3,
        metavar=("OLD_START", "OLD_END", "NEW_START"),
        default=(OLD_START, OLD_END, NEW_START),
        help="three sealed segment names without .jsonl.zst",
    )
    print(json.dumps(receipt(*parser.parse_args().segments), sort_keys=True, indent=2))
