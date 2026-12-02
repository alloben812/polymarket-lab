"""Verify the first complete Spotify headline settlement against the fixed C−48h window."""

from collections import Counter
from datetime import datetime
from hashlib import sha256
import gzip
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .annual_signals import assemble, index
from .annual_windows import study_window
from .catalog import market
from .recorder import raw
from .spotify_catalog_1522 import BAD_BUNNY, CATALOG, HOME
from .spotify_gap_0832 import audit_session, digest, entries, path, stamp, universe

DIRECT = CATALOG.with_name("spotify-direct-1725-20261202.json.gz")
FIXED_SCAN_END = 1796231400029716000  # Exclusive segment start; the tape covers C+1h.
OLD = "01796232300011643000"
NEW = "01796232330299222000"


def gamma_catalog():
    assert (
        digest(DIRECT)
        == "69a2ea6198f23e923959224e63b63c59b1ad9e7aa404c2029b14e96c41255eb7"
    )
    frozen = json.loads(gzip.decompress(CATALOG.read_bytes()))
    expected = {
        m["condition_id"]: m
        for m in frozen["markets"]
        if m["family"] == "spotify_wrapped"
    }
    events = [e for e in frozen["events"] if e["family"] == "spotify_wrapped"]
    saved = json.loads(gzip.decompress(DIRECT.read_bytes()))
    assert saved["events"].keys() == {e["event_id"] for e in events}
    catalogs, receipts = {}, {}
    for label in ("previous", "current"):
        rows = {}
        receipts[label] = {}
        for eid, pair in sorted(saved["events"].items()):
            version = pair[label]
            event = version["event"]
            state = json.dumps(
                event, ensure_ascii=False, sort_keys=True, separators=(",", ":")
            ).encode()
            assert (
                str(event["id"]) == eid
                and sha256(state).hexdigest() == version["state_sha256"]
            )
            receipts[label][eid] = {
                k: version[k]
                for k in ("received_ms", "response_sha256", "state_sha256")
            }
            for leg in event["markets"]:
                m = market(event, leg, "spotify_wrapped", version["received_ms"])
                cid = m["condition_id"]
                assert cid not in rows and all(
                    m[k] == expected[cid][k]
                    for k in ("role", "tokens", "outcomes", "event_id")
                )
                rows[cid] = m
        assert rows.keys() == expected.keys()
        catalogs[label] = rows
    return (
        catalogs["previous"],
        catalogs["current"],
        events,
        receipts,
        saved["events"]["117784"]["current"]["event"],
    )


def subscription(rows):
    previous = next(entries(path(OLD)))[3]
    fresh = next(entries(path(NEW)))[3]
    old, new = [universe(HOME, h) for h in (previous, fresh)]
    before, after = [
        {m["condition_id"]: m for m in universe_.markets} for universe_ in (old, new)
    ]
    removed = before.keys() - after.keys()
    assert (
        removed <= rows.keys()
        and after.keys() < before.keys()
        and all(after[k] == before[k] for k in after)
    )
    remaining = {cid: rows[cid] for cid in rows.keys() & after.keys()}
    assert remaining.keys() == {c for c, m in rows.items() if m["recordable"]}
    cutoff = next(
        r["confirmed_ns"]
        for k, _, _, r in entries(path(OLD))
        if k == "end" and r["reason"] == "catalog_changed"
    )
    start, end = [
        r
        for r in map(json.loads, (HOME / "gaps.jsonl").read_bytes().splitlines())
        if r["since_ns"] == cutoff
    ]
    assert start["planned"] and end["reason"] == start["reason"] == "catalog_changed"
    seen = audit_session([NEW], remaining, resume={})
    assert seen.first_wire == end["end_ns"]
    return dict(
        all_subscribed=[len(old.markets), len(new.markets)],
        removed_roles=Counter(rows[c]["role"] for c in removed),
        remaining={c: m["group_item_title"] for c, m in remaining.items()},
        cutoff=stamp(cutoff),
        detected=stamp(start["detected_ns"]),
        reconnected=stamp(seen.first_wire),
        gap_ns=seen.first_wire - cutoff,
        first_new_rotation=stamp(seen.confirmed),
        pairs_at_first_new_rotation=sorted(
            seen.known_since.keys() & seen.first_no.keys()
        ),
        universe_sha256=[old.digest, new.digest],
        segment_sha256={n: digest(path(n)) for n in (OLD, NEW)},
    )


def report():
    old, rows, events, receipts, headline = gamma_catalog()
    changed = [
        r for c, r in rows.items() if r["closed_winner"] != old[c]["closed_winner"]
    ]
    assert all(old[m["condition_id"]]["closed_winner"] is None for m in changed)
    signals = index(HOME, HOME.parent / "annual-index-v1", FIXED_SCAN_END)
    segment_sha = sha256(raw([(s["file"], s["sha256"]) for s in signals])).hexdigest()
    assert len(signals) == 506
    assert (
        segment_sha
        == "2c3dc8d8b67be0c43f476c4b2fb8191ed7e9afc7b7e237f1e988b7ab72c25507"
    )
    # assemble checks every supplied trade against its outcome token in the family catalog.
    scans = [
        dict(s, prints=[r for r in s["prints"] if r["family"] == "spotify_wrapped"])
        for s in signals
    ]
    catalog = dict(markets=list(rows.values()), events=events)
    candidates, settlements, retrospective = assemble(catalog, scans)
    (candidate,), (anchor_check,) = candidates, retrospective
    anchor = anchor_check["first_observed_qualifying_in_protocol_window"]
    assert anchor == candidate["first_observed"] == candidate["first_direct_yes"]
    assert (
        candidate["selection_used_settlement"] is False and anchor["cid"] == BAD_BUNNY
    )
    assert signals[-1]["confirmed_ns"] >= (anchor_check["C_ms"] + 3600000) * 10**6
    window, details = study_window(HOME, scans, catalog, anchor)
    levels = window["recorded_displayed_yes_at_5s"]
    head_times = sorted(
        datetime.fromisoformat(x["closedTime"]) for x in headline["markets"]
    )
    return dict(
        gamma=receipts,
        headline_event_closed_time=headline["closedTime"],
        close_range=[t.isoformat() for t in (head_times[0], head_times[-1])],
        winning_leg_closed_time=rows[BAD_BUNNY]["closed_time"],
        settlement=settlements["spotify_wrapped"],
        candidate=candidate,
        retrospective=anchor_check,
        newly_confirmed={
            role: Counter(m["closed_winner"] for m in changed if m["role"] == role)
            for role in ("headline", "side")
        },
        new_yes=[
            {
                k: m[k]
                for k in (
                    "event_id",
                    "event_slug",
                    "condition_id",
                    "group_item_title",
                    "closed_time",
                    "observed_ms",
                )
            }
            for m in changed
            if m["closed_winner"] == "Yes"
        ],
        side_totals=Counter(
            m["closed_winner"] or "unconfirmed"
            for m in rows.values()
            if m["role"] == "side"
        ),
        side_window=dict(
            start=stamp(window["start_ns"]),
            end_exclusive=stamp(window["stop_exclusive_ns"]),
            at_five=levels,
            side_markets=len(details),
            full_600s=sum(r["full_canonical_ns"] == 600_000_000_000 for r in details),
            gap_ns=window["source_gaps_ns"],
            trade_messages=sum(r["side_trade_messages"] for r in details),
            files=window["files"],
            rows_sha256=window["per_market_sha256"],
        ),
        tape=dict(
            segment_count=len(scans),
            through=stamp(scans[-1]["confirmed_ns"]),
            manifest_sha256=segment_sha,
        ),
        subscriptions=subscription(rows),
        snapshot_sha256={p.name: digest(p) for p in (DIRECT, CATALOG)},
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), sort_keys=True, indent=2, ensure_ascii=False))
