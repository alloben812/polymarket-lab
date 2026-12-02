"""Check dated-market and Spotify receipts during the December 2 sports WS outage."""

from collections import Counter
import gzip
import json

from latency.postgame.first_fill import ROOT as SPORT_ROOT, read_evidence
from .recorder import Depth
from .spotify_gap_0832 import CATALOG, HOME, digest, entries, path, stamp, universe

NAME = "01796222400014439000"
GAP = ("01796222400111317000.jsonl.zst", 11565)
BOOK = ("01796222521319912000.jsonl.zst", 2)


def receipt():
    sports, hashes = read_evidence(SPORT_ROOT, [GAP, BOOK])
    gap, book = sports[GAP], sports[BOOK]
    assert gap["kind"] == "gap" and book["kind"] == "book"
    start, stop = gap["since_ns"], book["recv_ns"]
    roster = {
        m["condition_id"]: m
        for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
        if m["family"] == "spotify_wrapped"
    }

    def groups(ids):
        return Counter(roster[c]["role"] for c in ids)

    touched_markets, spotify_frames = set(), set()
    messages, frame_counts = Counter(), Counter()
    last = before = outside = None
    max_ns = 0
    changes = []
    for kind, wall, mono, row in entries(path(NAME)):
        if kind == "header":
            u = universe(HOME, row)
            ix = {
                u.tokens[t]["i"]: (c, side)
                for c, m in roster.items()
                for t, side in zip(m["tokens"], m["outcomes"], strict=True)
            }
            session = row["session"]
            depths = {
                ix[i][0]: Depth([dict(bids), dict(asks)], ts, at, top)
                for i, ts, at, top, bids, asks in row["checkpoints"]
                if i in ix and ix[i][1] == "Yes"
            }
            direct_no = {
                ix[int(i)][0]
                for i, obs in row["mirror"].items()
                if int(i) in ix and ix[int(i)][1] == "No" and "m" in obs
            }
            valid = {
                c for c in direct_no & depths.keys() if depths[c].levels() is not None
            }
        if kind == "end":
            assert row["reason"] == "rotate" and row["confirmed_ns"] > stop
        if kind not in ("frame", "heartbeat") or outside is not None:
            continue
        if wall >= start:
            if before is None:
                before = groups(valid)
                left = last[0]
            max_ns = max(max_ns, mono - last[1])
            if wall > stop:
                outside = wall
                continue
            frame_counts[kind] += 1
        last = (wall, mono)
        if kind != "frame":
            continue
        touched = set()
        for event in row:
            tag, index = event[:2]
            if index not in ix:
                continue
            cid, side = ix[index]
            if wall >= start:
                touched_markets.add(cid)
                spotify_frames.add(wall)
                messages[tag] += 1
            if tag == "m" and side == "No":
                direct_no.add(cid)
                touched.add(cid)
            if tag in ("s", "d") and side == "Yes":
                depths.setdefault(cid, Depth()).apply(event, wall)
                touched.add(cid)
        for cid in sorted(touched):
            known = (
                cid in direct_no and cid in depths and depths[cid].levels() is not None
            )
            if known != (cid in valid) and wall >= start:
                changes.append([roster[cid]["slug"], stamp(wall), known])
            if known:
                valid.add(cid)
            else:
                valid.discard(cid)

    assert session < left < start < stop < outside
    return dict(
        sports_gap=[stamp(start), stamp(stop)],
        recorder_session=stamp(session),
        adjacent_frames=[stamp(left), stamp(outside)],
        max_frame_spacing_mono_ns=max_ns,
        frames=frame_counts,
        spotify_distinct_receive_times=len(spotify_frames),
        spotify_markets=len(touched_markets),
        spotify_updates=messages,
        pairs_before=before,
        pairs_after=groups(valid),
        book_changes=changes,
        sha256={**hashes, NAME: digest(path(NAME)), CATALOG.name: digest(CATALOG)},
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, sort_keys=True))
