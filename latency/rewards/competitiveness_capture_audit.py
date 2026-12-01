"""Check sealed C-13 captures for the exchange's competitiveness field, offline."""

from collections import Counter
from datetime import UTC, datetime
import hashlib
import io
import json
from pathlib import Path

import zstandard

from .capture import records
from .quoter_selection import read_snapshot

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "data/rewards/minutes"
REPORT = Path(__file__).with_name("reports") / "paper-a-6h.json"
AS_OF = datetime(2026, 12, 1, 5, 31, 1, tzinfo=UTC)
PEER_MINUTE = int(datetime(2026, 12, 1, 5, 21, tzinfo=UTC).timestamp()) // 60
API_KEY = b'"market_competitiveness"'
TYPES = (b"current", b"multi", b"fallback")


def utc(ms):
    return datetime.fromtimestamp(ms / 1000, UTC).isoformat(timespec="milliseconds")


def census():
    cutoff_ms = int(AS_OF.timestamp() * 1000)
    packet_counts, row_counts, minutes_present, field_counts = (
        Counter() for _ in range(4)
    )
    ticks, hits = [], []
    manifest = hashlib.sha256()
    completed = {}
    for path in sorted(CAPTURE.glob("*.jsonl.zst")):
        tick = int(path.name.partition(".")[0])
        if tick * 60000 >= cutoff_ms:
            break
        data = path.read_bytes()
        packets, counts, fields = Counter(), Counter(), Counter()
        seen_start = False
        end = None
        with zstandard.ZstdDecompressor().stream_reader(io.BytesIO(data)) as raw:
            for line in io.BufferedReader(raw):
                # The capture writer serializes packet type first, with compact JSON.
                if not line.startswith(b'{"type":"') or end is not None:
                    raise ValueError(f"invalid packet order or format in {tick}")
                kind = line[9 : line.index(b'"', 9)]
                if API_KEY in line:
                    fields[kind.decode()] += line.count(API_KEY)
                if kind in TYPES:
                    packets[kind.decode()] += 1
                    id_field = (
                        b'"conditionId":' if kind == b"fallback" else b'"condition_id":'
                    )
                    counts[kind.decode()] += line.count(id_field)
                elif kind == b"start":
                    if seen_start or json.loads(line)["minute"] != tick:
                        raise ValueError(f"incorrect start in {tick}")
                    seen_start = True
                elif kind == b"end":
                    end = json.loads(line)
        if not seen_start or not end or end["minute"] != tick:
            raise ValueError(f"unsealed minute {tick}")
        if end["finished_ms"] > cutoff_ms:
            continue
        completed[tick] = end["finished_ms"]
        packet_counts.update(packets)
        row_counts.update(counts)
        minutes_present.update(packets.keys())
        field_counts.update(fields)
        if fields:
            hits.append(tick)
        ticks.append(tick)
        manifest.update(f"{tick} {hashlib.sha256(data).hexdigest()}\n".encode())
    missing = sorted(set(range(ticks[0], ticks[-1] + 1)) - set(ticks))
    return dict(
        first_minute_utc=utc(ticks[0] * 60000),
        last_minute_utc=utc(ticks[-1] * 60000),
        last_sealed_utc=utc(completed[ticks[-1]]),
        sealed_minutes=len(ticks),
        absent_files_utc=[utc(t * 60000) for t in missing],
        input_manifest_sha256=manifest.hexdigest(),
        api_field_occurrences_by_packet=dict(field_counts),
        api_field_minutes=hits,
        listing_sources={
            k.decode(): dict(
                packets=packet_counts[k.decode()],
                market_rows=row_counts[k.decode()],
                minutes_present=minutes_present[k.decode()],
            )
            for k in TYPES
        },
    ), completed


def peer_minute_markets(completed):
    """Limit named candidates to the six-hour A report's quoted markets."""
    report = REPORT.read_bytes()
    ids = {
        row["cid"]
        for row in json.loads(report)["selected_markets_in_period"]
        if row["quote"]
    }
    names = {}
    sample = CAPTURE / f"{PEER_MINUTE}.jsonl.zst"
    with records(sample, skip_books=True) as packets:
        for packet in packets:
            if packet["type"] not in ("multi", "gamma", "fallback"):
                continue
            for m in packet["markets"]:
                cid = m.get("condition_id") or m.get("conditionId")
                if cid in ids and m.get("question"):
                    names[cid] = m["question"]
    patterns = (
        "Cheng Li-wun announced resignation",
        "P vs NP solved",
        "US x Iran effective ceasefire",
        "Vote of confidence in Knesset",
        "Hadamard Matrix Conjecture",
        'Will "Jingle Bell Rock',
        "Will the median home value in the US be less than $403,000",
    )
    candidates = {
        cid: {"question": q, "local_samples": {}}
        for cid, q in sorted(names.items())
        if q.startswith(patterns)
    }
    snapshots = []
    transitions = []
    last = {}
    for tick in range(PEER_MINUTE - 1, max(completed) + 1):
        snap = read_snapshot(CAPTURE / f"{tick}.jsonl.zst", tick, completed[tick])[
            "markets"
        ]
        counts = Counter()
        for cid, candidate in candidates.items():
            m = snap.get(cid, {})
            score = m.get("observed_competitor")
            state = "missing" if score is None else "zero" if score == 0 else "positive"
            counts[state] += 1
            if cid in last and state != last[cid]:
                transitions.append(
                    dict(
                        cid=cid,
                        previous_state=last[cid],
                        current_state=state,
                        minute_utc=utc(tick * 60_000),
                        book_utc=utc(m["book_ms"]) if m.get("book_ms") else None,
                    )
                )
            last[cid] = state
            candidate["local_samples"][utc(tick * 60_000)] = dict(
                observed_competitor=score,
                book_received_utc=utc(m["book_ms"]) if m.get("book_ms") else None,
                first_book_received_utc=utc(m["book_first_ms"])
                if m.get("book_first_ms")
                else None,
            )
        snapshots.append(
            dict(
                minute_utc=utc(tick * 60_000),
                candidates=len(candidates),
                **{k: counts[k] for k in ("zero", "positive", "missing")},
            )
        )
    return dict(
        first_window_report_sha256=hashlib.sha256(report).hexdigest(),
        quoted_markets_in_first_window=len(ids),
        matched_titles=len(names),
        peer_note_commit="31320de3fe815c016ed72f6e6531cf483b832987",
        peer_sample_size_reported=14,
        peer_exact_id_list_available=False,
        snapshots=snapshots,
        local_state_transitions=transitions,
        family_candidates=candidates,
    )


if __name__ == "__main__":
    coverage, completed = census()
    print(
        json.dumps(
            dict(
                asof_utc=AS_OF.isoformat(),
                capture=coverage,
                cross_section=peer_minute_markets(completed),
            ),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
    )
