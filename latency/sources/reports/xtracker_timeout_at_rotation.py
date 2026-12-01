"""Reproduce the first XTracker timeout classification after the December 1 worker replacement."""

from collections import Counter
from hashlib import sha256
import gzip
import json
import zlib

from .london_11c_check import records
from .recorder_recovery_check import ROOT, fingerprint
from .xtracker_worker_replacement import RESUMED

STOP = 1796141003275
NEXT = 1796141638087
LOW = 1796141591720
HIGH = 1796141612470


def audit():
    earlier = sorted(
        int(p.name)
        for p in ROOT.iterdir()
        if p.name.isdecimal() and RESUMED <= int(p.name) <= STOP
    )
    coverage = {}
    for stamp in earlier:
        file = ROOT / str(stamp) / "xtracker.jsonl.gz"
        seal = json.loads((ROOT / "reduced" / f"{stamp}.json").read_bytes())
        raw = file.read_bytes()
        if sha256(raw).hexdigest() != seal["files"][file.name]:
            raise ValueError("XTracker stream differs from the reduction")
        rows = [json.loads(line) for line in gzip.decompress(raw).splitlines()]
        counts = Counter(r["t"] for r in rows)
        if stamp != STOP and set(counts) != {"source_poll"}:
            raise ValueError("Earlier sealed segment contained another source event")
        coverage[stamp] = dict(counts=counts, sha256=seal["files"][file.name])
    terminal = rows[-1]
    if counts != {"source_poll": 176, "gap": 1} or terminal != {
        "t": "gap",
        "feed": "xtracker",
        "ms": 1796141604892,
        "reason": "URLError",
        "network_timeout": True,
        "recovery": "single_retry_if_time",
    }:
        raise ValueError("Natural timeout marker differs")
    folder = ROOT / str(STOP)
    donefile = folder / "done.json"
    done = json.loads(donefile.read_bytes())
    bookfile = folder / "book.jsonl.gz"
    books_sha = fingerprint(bookfile)
    if (
        books_sha != seal["files"][bookfile.name]
        or done["end"] != seal["end"]
        or done["errors"]
    ):
        raise ValueError("Sealed market stream differs")
    before = None
    last = None
    selected = Counter()
    gaps = []
    segment_starts = []
    for row in records(bookfile):
        at = row["ms"]
        if row["t"] == "market":
            last = at
            if at < LOW:
                before = at
            elif at <= HIGH:
                selected[at, row["e"]["event_type"]] += 1
        elif row["t"] == "gap":
            gaps.append(at)
        elif row["t"] == "segment":
            segment_starts.append(at)
    # The prefix was already physically present while this next segment was open.
    new = ROOT / str(NEXT)
    with (new / "book.jsonl.gz").open("rb") as f:
        prefix = f.read(131072)
    if len(prefix) != 131072:
        raise ValueError("Incomplete saved prefix")
    mfile = new / "manifest.json"
    markets = json.loads(mfile.read_bytes())["markets"]
    tokens = {t for m in markets for t in m["tokens"].values()}
    lines = zlib.decompressobj(31).decompress(prefix).split(b"\n")[:-1]
    mrows = [r for r in map(json.loads, lines) if r["t"] == "market"]
    first = mrows[0]["ms"]
    seeded = {
        r["e"]["asset_id"]
        for r in mrows
        if r["ms"] == first
        and r["e"]["event_type"] == "book"
        and isinstance(r["e"].get("bids"), list)
        and isinstance(r["e"].get("asks"), list)
    }
    if mrows[-1]["ms"] <= first or seeded != tokens or len(tokens) != 2 * len(markets):
        raise ValueError("Incomplete first group of public market snapshots")
    return dict(
        segment=STOP,
        source_counts_since_replacement=coverage,
        source_marker=terminal,
        last_successful_source_poll=rows[-2],
        done=done,
        done_sha256=fingerprint(donefile),
        marker_to_seal_ms=done["end"] - terminal["ms"],
        book_sha256=books_sha,
        market=dict(
            search_ms=[LOW, HIGH],
            before_ms=before,
            rows_within=[
                dict(ms=ms, kind=k, count=n) for (ms, k), n in sorted(selected.items())
            ],
            segment_start_ms=segment_starts,
            gap_markers_ms=gaps,
            last_ms=last,
        ),
        next_segment=dict(
            start=NEXT,
            manifest_sha256=fingerprint(mfile),
            first_market_ms=first,
            first_full_book_tokens=len(seeded),
            markets=len(markets),
            prefix_bytes=len(prefix),
            prefix_sha256=sha256(prefix).hexdigest(),
        ),
        market_interreceipt_ms=first - last,
    )


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2, sort_keys=True))
