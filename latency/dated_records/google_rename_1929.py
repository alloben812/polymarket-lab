"""Verify two Google side-market renames and the three surviving Spotify book pairs."""

import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .annual_signals import HEADLINES
from .settlement_history import versions
from .spotify_gap_0832 import (
    HOME,
    audit_session,
    digest,
    entries,
    path,
    stamp,
    universe,
)

SEGMENTS = {
    "01796239500007777000": "dc46d36fcdb81769cb9fce9f23b690351a6c11bc94742eb59e7e7a78b64198f9",
    "01796239753201308000": "161429c5eca40713bf5519ccf1ba5fbe3aa8af5fc7fccac5fa92c259415bd079",
    "01796239800012938000": "d6bb844bbe09bdfbd302a079fb241ddc5b920cd0093bf92a24bbd9dff093be0c",
}
DIRECT = {
    "0x03844853d00a10172769540347c4f603149507d7d7346c4bf690de7af358870f": (
        "779096",
        1796232307754,
        1796239731685,
    ),
    "0x89e68bf37af2dade349cbf797e359c7188782bb687ff720cd2ad1a798c3b953a": (
        "715394",
        1796232289796,
        1796239713688,
    ),
}


def report():
    old, new, following = SEGMENTS
    for n, sha in SEGMENTS.items():
        assert digest(path(n)) == sha
    before, after = [universe(HOME, next(entries(path(n)))[3]) for n in (old, new)]
    x, y = [{m["condition_id"]: m for m in u.markets} for u in (before, after)]
    assert len(x) == 999 and x.keys() == y.keys()
    changed = {cid for cid in x if x[cid] != y[cid]}
    assert changed == DIRECT.keys()
    renamed = {}
    for cid, (eid, earlier, current) in DIRECT.items():
        assert {k for k in x[cid] if x[cid][k] != y[cid][k]} == {"slug"}
        records = [
            v
            for v in versions(HOME.parent, eid, changes_only=False)
            if earlier <= v["received_ms"] <= current
        ]
        assert [v["received_ms"] for v in records] == [earlier, current]
        observations = []
        for v, contract in zip(records, (x[cid], y[cid]), strict=True):
            (leg,) = [r for r in v["event"]["markets"] if r.get("conditionId") == cid]
            assert (
                contract["slug"] == leg["slug"]
                and str(v["event"]["id"]) == eid
                and contract["event_slug"] == v["event"]["slug"]
                and contract["event_slug"] != HEADLINES[contract["family"]]
                and not leg["closed"]
                and json.loads(leg["clobTokenIds"]) == contract["tokens"]
            )
            observations.append(
                dict(
                    received=stamp(v["received_ms"] * 10**6),
                    market_id=leg["id"],
                    name=leg["groupItemTitle"],
                    response_sha256=v["response_sha256"],
                    state_sha256=v["state_sha256"],
                    closed=leg["closed"],
                )
            )
        assert observations[0]["market_id"] == observations[1]["market_id"]
        renamed[eid] = {"cid": cid, "observations": observations}

    footer = next(r for k, _, _, r in entries(path(old)) if k == "end")
    assert footer["reason"] == "catalog_changed"
    cutoff = footer["confirmed_ns"]
    start, end = [
        r
        for r in map(json.loads, (HOME / "gaps.jsonl").read_bytes().splitlines())
        if r["since_ns"] == cutoff
    ]
    assert start["planned"] and start["reason"] == end["reason"] == "catalog_changed"
    scope = {c: m for c, m in y.items() if m["family"] == "spotify_wrapped"}
    assert len(scope) == 3
    session = audit_session([new, following], scope, resume={})
    assert session.first_wire == end["end_ns"]
    return dict(
        contracts=999,
        universe_sha256=[before.digest, after.digest],
        renames=renamed,
        last_before=stamp(cutoff),
        detected=stamp(start["detected_ns"]),
        first_after=stamp(session.first_wire),
        gap_ns=session.first_wire - cutoff,
        through=stamp(session.confirmed),
        segment_sha256=SEGMENTS,
        spotify={
            m["slug"]: dict(
                first_yes=stamp(session.first_yes[c])
                if c in session.first_yes
                else None,
                first_no=stamp(session.first_no[c]) if c in session.first_no else None,
                pair_since=stamp(max(session.known_since[c], session.first_no[c]))
                if c in session.known_since and c in session.first_no
                else None,
            )
            for c, m in scope.items()
        },
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
