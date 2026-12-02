"""Find simultaneous Spotify YES depth loss using sealed, contiguous recorder segments."""

from collections import Counter, defaultdict
import json

from . import spotify_books_1955 as prior
from .spotify_gap_0832 import entries, path, stamp

FILES = {
    "01796241600000869000": "9fa56a50eff5932a8115103e1877520dd6d91f194c3827fb37f22cbc9707d1e7",
    "01796241900025021000": "374049868916c5f9dc88b49f252b012d0f7b03b4d06434e1e8789bd83c908058",
}
START = 1796241600000869000
END = 1796242200031921000


def report():
    data = prior.report((*prior.FILES, *FILES))
    assert all(data["segment_sha256"][key] == sha for key, sha in FILES.items())
    initial = set(data["sealed_states"][stamp(START)])
    current = set(initial)
    events = defaultdict(list)
    for name, rows in data["transitions"].items():
        for row in rows:
            if START < row["received_ns"] <= END:
                events[row["received_ns"]].append((name, row))

    intervals = []
    for ns, changes in sorted(events.items()):
        old = set(current)
        for name, row in changes:
            if row["known"]:
                current.add(name)
            else:
                current.discard(name)
        if old and not current:
            intervals.append(dict(start_ns=ns, last_valid=sorted(old), loss=changes))
        if not old and current:
            intervals[-1].update(
                end_ns=ns, duration_ns=ns - intervals[-1]["start_ns"], restored=changes
            )
    assert current == set(data["sealed_states"][stamp(END)])
    (gap,) = intervals
    stats = Counter()
    for file in FILES:
        for kind, ns, _, row in entries(path(file)):
            if gap["start_ns"] <= ns < gap["end_ns"]:
                if kind == "frame":
                    stats["data_frames"] += 1
                    stats["trade_messages"] += sum(x[0] == "t" for x in row)
                elif kind == "heartbeat":
                    stats["heartbeats"] += 1
    return dict(
        opening=sorted(initial),
        half=data["sealed_states"]["2026-12-02T20:05:00.025021000Z"],
        closing=sorted(current),
        duration_without_any_book=intervals,
        messages_in_half_open_interval=stats,
        universe_sha256=data["universe_sha256"],
        session=data["session"],
        segment_sha256=FILES,
    )


if __name__ == "__main__":
    with prior.transfer_lock(prior.DATA):
        print(json.dumps(report(), indent=2, sort_keys=True, ensure_ascii=False))
