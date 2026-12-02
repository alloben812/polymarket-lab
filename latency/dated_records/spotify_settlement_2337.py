"""Verify Spotify's final three settlements and the end of recorder subscriptions."""

from collections import Counter
from datetime import UTC, datetime, timedelta
import gzip
from hashlib import sha256
import json
from pathlib import Path

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA

from .catalog import market
from .spotify_gap_0832 import (
    HOME,
    audit_session,
    digest,
    entries,
    path,
    stamp,
    universe,
)
from .spotify_settlement_1725 import DIRECT

DELTA = Path(__file__).with_name("spotify-direct-2337-delta.json")
SESSION = (
    "01796252697558536000",
    "01796252700051036000",
    "01796253000016237000",
    "01796253300012408000",
    "01796253600019337000",
    "01796253900011358000",
    "01796254200009549000",
    "01796254500010740000",
)
NEW = "01796254655315028000"


def state_sha(event):
    return sha256(
        json.dumps(
            event, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def payouts():
    assert (
        digest(DELTA)
        == "9a4cb50932e17c4752bfe789c7d02df59cc32b2ebf65d360b7e204d48ac9f237"
    )
    delta = json.loads(DELTA.read_bytes())
    assert digest(DIRECT) == delta["base_sha256"]
    previous = json.loads(gzip.decompress(DIRECT.read_bytes()))["events"]
    assert previous.keys() == delta["events"].keys()
    rows, newly_closed, events = {}, {}, {}
    for eid, history in previous.items():
        event = history["current"]["event"]
        patch = delta["events"][eid]
        assert state_sha(event) == patch["previous"]["state_sha256"]
        event.update(patch["event_updates"])
        assert str(event["id"]) == eid and event["closed"] is True
        winners = []
        for leg in event["markets"]:
            cid = leg["conditionId"]
            assert cid not in rows
            if cid in patch["market_updates"]:
                assert (
                    leg["closed"] is False and leg["umaResolutionStatus"] == "proposed"
                )
                leg.update(patch["market_updates"][cid])
            assert leg["closed"] is True and leg["umaResolutionStatus"] == "resolved"
            row = market(event, leg, "spotify_wrapped", patch["current"]["received_ms"])
            assert row["closed_winner"] in ("Yes", "No")
            rows[cid] = row
            if row["closed_winner"] == "Yes":
                winners.append(row["group_item_title"])
            if cid in patch["market_updates"]:
                newly_closed[cid] = {
                    "name": row["group_item_title"],
                    "market_id": row["market_id"],
                    "closed": row["closed_time"],
                    "winner": row["closed_winner"],
                    "previous_open": stamp(patch["previous"]["received_ms"] * 10**6),
                    "first_received": stamp(patch["current"]["received_ms"] * 10**6),
                    "response_sha256": patch["current"]["response_sha256"],
                }
        assert (
            state_sha(event) == patch["current"]["state_sha256"] and len(winners) == 1
        )
        events[eid] = [len(event["markets"]), winners[0]]
    assert len(rows) == 572 and len(newly_closed) == 3
    return rows, newly_closed, events


def report():
    rows, closed, events = payouts()
    before, after = [
        universe(HOME, next(entries(path(n)))[-1]) for n in (SESSION[-1], NEW)
    ]
    old, new = [{m["condition_id"]: m for m in u.markets} for u in (before, after)]
    assert set(closed) == old.keys() - new.keys() == old.keys() & rows.keys()
    assert new == {k: v for k, v in old.items() if k not in closed}
    active = {k: old[k] for k in closed}
    last = audit_session(SESSION, active, final_reason="catalog_changed", resume={})
    restored = audit_session([NEW], {}, resume={})
    start, end = [
        r
        for r in map(json.loads, (HOME / "gaps.jsonl").read_bytes().splitlines())
        if r["since_ns"] == last.confirmed
    ]
    assert start["planned"] and start["reason"] == end["reason"] == "catalog_changed"
    assert restored.first_wire == end["end_ns"]
    for cid, row in closed.items():
        pair = max(last.first_yes[cid], last.first_no[cid])
        close_time = datetime.fromisoformat(row["closed"])
        close_ns = (
            (close_time - datetime(1970, 1, 1, tzinfo=UTC))
            // timedelta(microseconds=1)
            * 1000
        )
        row.update(
            first_pair=stamp(pair),
            max_ns_before_close=close_ns - pair,
            current_pair_since=stamp(last.known_since.get(cid)),
        )
    return dict(
        events=events,
        new_settlements=closed,
        totals={
            role: Counter(
                m["closed_winner"] for m in rows.values() if m["role"] == role
            )
            for role in ("headline", "side")
        },
        market_count=[len(old), len(new)],
        token_count=[len(before.tokens), len(after.tokens)],
        spotify_subscribed=[len(rows.keys() & m.keys()) for m in (old, new)],
        previous_confirmed=stamp(last.confirmed),
        gap_detected=stamp(start["detected_ns"]),
        reconnected=stamp(restored.first_wire),
        gap_ns=restored.first_wire - last.confirmed,
        sealed_through=stamp(restored.confirmed),
        universes=[before.digest, after.digest],
        segment_sha256={n: digest(path(n)) for n in (*SESSION, NEW)},
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), ensure_ascii=False, sort_keys=True, indent=2))
