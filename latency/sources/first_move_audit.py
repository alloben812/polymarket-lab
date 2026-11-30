"""Evidence available for a first-reaction audit, independent of the estimator; offline."""

import argparse
from collections import Counter, defaultdict
from datetime import UTC, datetime
import gzip
from hashlib import sha256, file_digest
import json
from pathlib import Path

from .first_reaction import Tape, WINDOW, observe
from .watcher import DATA


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def stamp(ts):
    return datetime.fromtimestamp(ts / 1000, UTC).isoformat(timespec="milliseconds")


def sensitivity(market, fact, tape, end):
    """Evaluate every integer-ms anchor inside a relay-reading bracket by equal segments.

    Baseline and next message change only after an exchange timestamp; a 60 s
    horizon gains a message when the starting millisecond equals its timestamp minus 60 s.
    """
    lo, hi = fact.get("previous_ms"), fact["received_ms"]
    if (
        not isinstance(lo, int)
        or fact.get("source_ms") is not None
        or not 0 < hi - lo <= WINDOW
    ):
        return None
    tokens = market["tokens"].values()
    change_points = {lo, hi + 1, hi}
    for token in tokens:
        for ts, _, _ in tape.rows[token]:
            for point in (ts, ts + 1, ts - WINDOW):
                if lo <= point <= hi:
                    change_points.add(point)
    points = sorted(change_points)
    quality = {k: Counter() for k in ("quote", "trade")}
    possible = {k: set() for k in quality}
    extrema = {}
    for left, right in zip(points, points[1:]):
        out = observe(market, {**fact, "source_ms": left}, tape, end + 1, end)
        if out["anchor_basis"] != "nominal_source_clock":
            raise ValueError("unexpected sensitivity anchor")
        for kind in quality:
            outcome = out[kind]
            quality[kind][outcome["quality"]] += right - left
            if outcome["received_ms"] is not None:
                possible[kind].add(outcome["received_ms"])
        if left in (lo, hi):
            extrema["old" if left == lo else "receipt"] = {
                kind: out[kind] for kind in quality
            }
    info = observe(market, fact, tape, end + 1, end)
    return dict(
        assumption="hypothetical event millisecond between the two LOCAL relay readings; no source event timestamp",
        possible_anchor_ms=hi - lo + 1,
        as_recorded={k: info[k] for k in ("anchor_basis", "quote", "trade")},
        endpoint_diagnostics=extrema,
        metrics={
            k: {
                "anchor_ms_by_quality": quality[k],
                "possible_first_market_ms": sorted(possible[k]),
                "receipt_minus_first_range_ms": (
                    [hi - max(possible[k]), hi - min(possible[k])]
                    if possible[k]
                    else None
                ),
            }
            for k in quality
        },
    )


def raw_witnesses(folder, manifest, facts):
    """Describe literal message counts on both bound tokens; these are not a signal-time estimate."""
    markets = {m["condition_id"]: m for m in manifest["markets"]}
    watches = defaultdict(list)
    result = []
    for f in facts:
        m = markets[f["condition_id"]]
        pair = m["tokens"]
        if f["token"] != pair[f["outcome"]] or len(set(pair.values())) != 2:
            raise ValueError("invalid prebinding")
        low = f.get("previous_ms")
        if not isinstance(low, int):
            low = f["received_ms"]
        high = f["received_ms"]
        row = dict(
            condition=f["condition_id"],
            event=f["event"],
            moment=f.get("moment", f["key"]),
            directed_outcome=f["outcome"],
            prev_ms=low,
            source_receipt_ms=high,
            source_event_ms=f["source_ms"],
            phases={
                ph: Counter()
                for ph in ("old_minus_60s", "between_reads", "after_receipt_60s")
            },
            pre_depth_tokens=set(),
            pre_bbo_tokens=set(),
            prior_book_ms={},
            prior_bbo_ms={},
            first_trade_in_interval_ms=None,
            first_trade_after_receipt_ms=None,
            gaps_ms=[],
        )
        result.append(row)
        for token in pair.values():
            watches[token].append(row)
    tape = Tape(watches)
    with gzip.open(folder / "book.jsonl.gz", "rt") as data:
        for line in data:
            r = json.loads(line)
            tape.accept(r)
            ts = r["ms"]
            if r["t"] in ("gap", "segment"):
                since = r.get("uncertain_since")
                low = min(ts, since + 1) if isinstance(since, int) else ts
                for out in result:
                    if (
                        low <= out["source_receipt_ms"] + 60_000
                        and ts >= out["prev_ms"] - 60_000
                    ):
                        out["gaps_ms"].append([low, ts])
                continue
            if r["t"] != "market":
                continue
            ev = r["e"]
            token = ev["asset_id"]
            kind = ev["event_type"]
            for out in watches.get(token, ()):
                lower = out["prev_ms"]
                upper = out["source_receipt_ms"]
                if ts < lower:
                    if kind == "book":
                        out["prior_book_ms"][token] = ts
                    if kind == "best_bid_ask":
                        out["prior_bbo_ms"][token] = ts
                if lower - 60_000 <= ts < lower:
                    phase = "old_minus_60s"
                elif lower <= ts < upper:
                    phase = "between_reads"
                elif upper <= ts <= upper + 60_000:
                    phase = "after_receipt_60s"
                else:
                    continue
                out["phases"][phase][kind] += 1
                if phase == "old_minus_60s":
                    if kind == "book":
                        out["pre_depth_tokens"].add(token)
                    if kind == "best_bid_ask":
                        out["pre_bbo_tokens"].add(token)
                if kind == "last_trade_price":
                    field = {
                        "between_reads": "first_trade_in_interval_ms",
                        "after_receipt_60s": "first_trade_after_receipt_ms",
                    }.get(phase)
                    if field and out[field] is None:
                        out[field] = ts
    end = json.loads((folder / "done.json").read_bytes())["end"]
    for out, f in zip(result, facts, strict=True):
        out["sensitivity"] = sensitivity(markets[f["condition_id"]], f, tape, end)
        for typ in ("pre_depth_tokens", "pre_bbo_tokens"):
            out[typ] = len(out[typ])
        for k in ("prior_book_ms", "prior_bbo_ms"):
            out[k] = sorted(out[k].values())
    return result


def audit(root, last):
    finals = sorted(
        p
        for p in (root / "reduced").glob("*.json")
        if p.stem.isdigit() and int(p.stem) <= last
    )
    if not finals or int(finals[-1].stem) != last:
        raise ValueError("unsealed census cutoff")
    source_sha = sha256()
    groups = defaultdict(
        lambda: dict(
            rows=0,
            final_rows=0,
            event_set=set(),
            moments=set(),
            raw=0,
            legacy=0,
            clock=Counter(),
            source=Counter(),
            legacy_quote_quality=Counter(),
            bounded_quality=Counter(),
        )
    )
    markets = set()
    activity = Counter()
    raw_inputs = {}
    raw_proofs = []
    seen = set()
    active = Counter()
    raw_chunks = 0
    time_first = None
    time_last = None
    manifest_digests = 0
    gaps = []
    for f in finals:
        d = json.loads(f.read_bytes())
        folder = root / f.stem
        m = json.loads((folder / "manifest.json").read_bytes())
        end = json.loads((folder / "done.json").read_bytes())["end"]
        if (
            d["manifest_sha256"] != digest(folder / "manifest.json")
            or d["start"] != m["start"]
            or d["end"] != end
        ):
            raise ValueError(f"manifest/end mismatch for {f.stem}")
        manifest_digests += 1
        source_sha.update(f"{f.name} {digest(f)}\n".encode())
        if time_last is not None:
            gaps.append(d["start"] - time_last)
        if time_first is None:
            time_first = d["start"]
        time_last = end
        markets.update(mk["condition_id"] for mk in m["markets"])
        active.update(set(d["families"]))
        raw = (folder / "book.jsonl.gz").is_file()
        raw_chunks += raw
        activity.update(d["counts"])
        local = []
        for r in d["facts"]:
            ident = (r["condition_id"], r["source"], r["key"])
            if ident in seen:
                continue
            seen.add(ident)
            g = groups[r["family"]]
            g["rows"] += 1
            g["final_rows"] += r["final"] is True
            g["moments"].add((r["event"], r.get("moment", r["key"])))
            g["event_set"].add(r["event"])
            g["raw"] += raw
            g["legacy"] += not raw
            g["source"][r["source"]] += 1
            g["legacy_quote_quality"][r["quality"]] += 1
            if r.get("bounded_timing"):
                g["bounded_quality"][r["bounded_timing"]["quality"]] += 1
            if r.get("source_ms") is None:
                quality = "source_timestamp_absent"
            elif (
                r.get("source_time_bounds_ms")
                and r["source_time_bounds_ms"][1] > r["received_ms"]
            ):
                quality = "upper_bound_after_first_receipt"
            else:
                quality = "requires_first_reaction_review"
            g["clock"][quality] += 1
            local.append(r)
        if raw and local:
            h = digest(folder / "book.jsonl.gz")
            if h != d["files"]["book.jsonl.gz"]:
                raise ValueError("raw book digest mismatch")
            raw_inputs[f.stem] = h
            raw_proofs.extend(raw_witnesses(folder, m, local))
    rooms = {}
    for key, g in groups.items():
        rooms[key] = {
            **g,
            "event_set": sorted(g["event_set"]),
            "moments": sorted([list(x) for x in g["moments"]]),
        }
    # Freeze the nearest local time-service diagnostics for each distinct fact time.
    # These quantify the Mac clock and cannot recover a publisher timestamp.
    sync_files = root.parent / "mac-clock"
    sync = (
        [json.loads(p.read_bytes()) for p in sync_files.glob("[0-9]*.json")]
        if sync_files.exists()
        else []
    )
    anchors = sorted({r["source_receipt_ms"] for r in raw_proofs})
    bounds = []
    for f in finals:
        for o in json.loads(f.read_bytes())["facts"]:
            if o.get("source_time_bounds_ms"):
                item = (
                    o["source_ms"],
                    tuple(o["source_time_bounds_ms"]),
                    o["received_ms"],
                )
                bounds.append(item)
    anchors.extend(x[0] for x in bounds)
    nearest_clock = (
        {
            stamp(t): min(sync, key=lambda r: abs(r["end_ms"] - t))
            for t in sorted(set(anchors))
        }
        if sync
        else {}
    )
    unknown = all(
        not g["clock"].get("requires_first_reaction_review") for g in rooms.values()
    )
    return dict(
        first_start=stamp(time_first),
        only_unusable_source_anchors=unknown,
        known_quote_lags=0 if unknown else None,
        known_trade_lags=0 if unknown else None,
        observed_zero_lags=0 if unknown else None,
        clock_bounds_ms=[list(row) for row in sorted(set(bounds))],
        nearest_mac_clock=nearest_clock,
        end_exclusive=stamp(time_last),
        through=last,
        completed_chunks=len(finals),
        verified_manifests=manifest_digests,
        reduced_index_sha256=source_sha.hexdigest(),
        raw_book_chunks=raw_chunks,
        unique_markets=len(markets),
        intervals_by_family=active,
        between_chunks_gap_count=sum(x > 0 for x in gaps),
        between_chunks_gap_ms=sum(max(0, x) for x in gaps),
        counts_all_markets=activity,
        families=rooms,
        raw_input_sha256=raw_inputs,
        raw_fact_evidence=raw_proofs,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--through",
        type=int,
        required=True,
        help="inclusive sealed chunk start in milliseconds UTC",
    )
    parser.add_argument("--root", type=Path, default=DATA)
    args = parser.parse_args()
    print(
        json.dumps(
            audit(args.root, args.through), indent=2, sort_keys=True, allow_nan=False
        )
    )
