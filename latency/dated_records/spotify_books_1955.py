"""Check local Spotify book interruptions and the dated feed during the sports disconnect."""

from collections import Counter
from decimal import Decimal
import json

from latency.book_gate.part_b_net import transfer_lock
from latency.run import DATA
from .recorder import Depth
from .spotify_gap_0832 import HOME, digest, entries, path, stamp, universe

FILES = (
    "01796240400016534000",
    "01796240700009264000",
    "01796241000010943000",
    "01796241300012800000",
)
SPORT = (1796241219269964000, 1796241311301693000)
EXPECTED_SCOPE = "39b9b7dcf85d6bc7b5420e676a44fab31536b9e05dd25bff6257400959a53c47"


def describe(depth):
    if depth.sides is None:
        return None
    bids, asks = depth.sides
    return [
        str(max(map(Decimal, bids), default=Decimal(0))),
        str(min(map(Decimal, asks), default=Decimal(1))),
    ]


def report(files=FILES):
    scopes, transitions, books, valid = {}, {}, {}, {}
    receipts, seals = {}, {}
    frames, heartbeats, events = [], 0, Counter()
    before = after = None
    session = previous = None
    for name in files:
        file = path(name)
        receipts[name] = digest(file)
        for kind, wall, mono, row in entries(file):
            if kind == "header":
                u = universe(HOME, row)
                assert u.digest == EXPECTED_SCOPE and (
                    previous is None or previous == wall
                )
                if session is None:
                    session = row["session"]
                    for market in u.markets:
                        if market["family"] != "spotify_wrapped":
                            continue
                        (yes,) = [
                            t
                            for t, s in zip(
                                market["tokens"], market["outcomes"], strict=True
                            )
                            if s == "Yes"
                        ]
                        scopes[u.tokens[yes]["i"]] = market["slug"]
                    assert len(scopes) == 3
                    for i, ts, last, top, bids, asks in row["checkpoints"]:
                        if i in scopes:
                            books[i] = Depth([dict(bids), dict(asks)], ts, last, top)
                    assert set(scopes) == set(books) and all(
                        d.levels() is not None for d in books.values()
                    )
                    transitions = {cid: [] for cid in scopes.values()}
                    valid = dict.fromkeys(books, True)
                assert session == row["session"]
            elif kind == "end":
                assert row["reason"] == "rotate"
                previous = row["confirmed_ns"]
                seals[stamp(previous)] = sorted(scopes[i] for i in scopes if valid[i])
            elif kind in ("frame", "heartbeat"):
                if wall < SPORT[0]:
                    before = (wall, mono)
                elif wall > SPORT[1] and after is None:
                    after = (wall, mono)
                if SPORT[0] <= wall <= SPORT[1]:
                    frames.append((wall, mono))
                    if kind == "heartbeat":
                        heartbeats += 1
                    else:
                        events.update(ev[0] for ev in row)
                if kind != "frame":
                    continue
                changed = {}
                for update in row:
                    tag, i, ts, *_ = update
                    if tag in ("s", "d") and i in books:
                        changed.setdefault(i, []).append([tag, ts, books[i].venue_ms])
                        books[i].apply(update, wall)
                for i, updates in changed.items():
                    book = books[i]
                    known = book.levels() is not None
                    if known != valid[i]:
                        transitions[scopes[i]].append(
                            dict(
                                received_ns=wall,
                                known=known,
                                updates=updates,
                                rebuilt=describe(book),
                                reported_top=book.top,
                            )
                        )
                        valid[i] = known
    assert before and after and frames
    stamps = [before, *frames, after]
    return dict(
        segment_sha256=receipts,
        universe_sha256=EXPECTED_SCOPE,
        session=stamp(session),
        sealed_states=seals,
        transitions=transitions,
        sports_overlap=dict(
            boundaries=list(map(stamp, SPORT)),
            dated_receipts=len(frames),
            data_frames=len(frames) - heartbeats,
            heartbeats=heartbeats,
            event_counts=events,
            first=stamp(frames[0][0]),
            last=stamp(frames[-1][0]),
            preceding=stamp(before[0]),
            following=stamp(after[0]),
            maximum_adjacent_ns=[
                max(b[k] - a[k] for a, b in zip(stamps, stamps[1:])) for k in (0, 1)
            ],
        ),
    )


if __name__ == "__main__":
    with transfer_lock(DATA):
        print(json.dumps(report(), indent=2, sort_keys=True, ensure_ascii=False))
