"""Independent NHL archive gate, using receipt-ordered observations across hour boundaries."""

import argparse
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
from math import isfinite
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import fcntl
from hashlib import sha256
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
import time

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from latency.nhl.replay import replay_game
from latency.run import DATA, write_json
from latency.tape_sweep.fetch import exclusion_until
from .frames import frames, token
from .one_market import FIELDS
from .preflight import HOURS, ROOT, REVISION

OUT = DATA / "book_gate" / "hours"
SOURCE = Path(__file__).parent
HOUR = 3_600_000
EXPECTED = dict(zip(HOURS, [38.7, 20.7, 154.3, 91.4, 48.2]))
VERSION = 1  # baseline report format
HISTORY_VERSION = 2
MIN_HISTORY_MS = 100_000
# sha256 of the JSON map of scorer file hashes at the original paced launch, 2f0a7e5.
BASELINE_CODE_HASH = "bcfa9cac640e7e0bb88daaa00e5bd36f4c1613acbc811525ca86638c347917a7"
BASELINE_COMMIT = "2f0a7e515386258a3d17066ab1fd77d36f647976"
BASELINE_LEGACY_SHA = "ca9737a249239c854668eabc16738459ae8285f5baa9f645c19b71ce09af2f23"
PROTOCOL_HASH = "2d921ee60081371e8a6825ce31dcd292d9cdbdea1972417addb6d4957d63b04c"


def nearby(hour, delta):
    return (datetime.fromisoformat(hour) + timedelta(hours=delta)).strftime(
        "%Y-%m-%dT%H"
    )


def ms(hour):
    return int(datetime.fromisoformat(hour).replace(tzinfo=UTC).timestamp() * 1000)


def protect():
    # Yield before each network request and row group so macro recorders take priority.
    while end := exclusion_until(time.time(), safety=60):
        time.sleep(min(30, max(1, end - time.time())))


class PacedReader:
    """One public request at a time; keep a suspended object's verified prefix in RAM."""

    def __init__(self, mib_s=1.5):
        if not isfinite(mib_s) or mib_s <= 0:
            raise ValueError("bandwidth must be positive")
        self.mib_s = mib_s
        self.interval = 1.0
        self.next_request = 0.0
        self.next_health = 0.0
        self.rate = mib_s
        self.paused = False

    def health(self):
        mono = time.monotonic()
        if mono >= self.next_health:
            self.next_health = mono + 1
            self.paused = (OUT / "pause").is_file() or bool(
                exclusion_until(time.time(), safety=60)
            )
            now = time.time_ns() // 1_000_000
            state_file = DATA / "nhl/status.json"
            active = False
            if state_file.exists():
                info = json.loads(state_file.read_bytes())
                active = (
                    bool(info.get("active"))
                    or 0 < (info.get("next_capture_ms") or 0) - now <= 120_000
                )
            self.rate = min(self.mib_s, 0.375) if active else self.mib_s
        return self.paused, self.rate

    def fetch(self, url, cap):
        body = bytearray()
        failures = 0
        expected = None
        while True:
            while self.health()[0]:
                time.sleep(1)
            time.sleep(max(0.0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + self.interval
            headers = {
                "User-Agent": "polymarket-lab public archive research/1",
                "Accept-Encoding": "identity",
            }
            if body:
                headers["Range"] = f"bytes={len(body)}-"
            try:
                with urlopen(Request(url, headers=headers), timeout=25) as response:
                    if body and (
                        response.status != 206
                        or expected is None
                        or response.headers.get("Content-Range")
                        != f"bytes {len(body)}-{expected - 1}/{expected}"
                    ):
                        raise ValueError(
                            "server did not resume the exact immutable object"
                        )
                    if not body:
                        if response.status != 200:
                            raise ValueError(
                                "unexpected status for complete archive object"
                            )
                        length = response.headers.get("Content-Length")
                        expected = int(length) if length else None
                        if expected is not None and expected > cap:
                            raise ValueError("archive object exceeds byte cap")
                    while True:
                        if expected is not None and len(body) == expected:
                            return body
                        paused, rate = self.health()
                        if paused:
                            break
                        tick = time.monotonic()
                        piece = response.read(min(64 * 1024, cap + 1 - len(body)))
                        if not piece:
                            if expected is not None and len(body) != expected:
                                raise IncompleteRead(b"")
                            return body
                        body.extend(piece)
                        if len(body) > cap:
                            raise ValueError("archive object exceeds byte cap")
                        # No credit accrues during network stalls or pauses.
                        time.sleep(
                            max(
                                0,
                                len(piece) / (rate * 1024**2)
                                - (time.monotonic() - tick),
                            )
                        )
                # A protected window can last longer than the upstream socket timeout.
                # Close the socket now and explicitly resume the verified prefix later.
                if expected is None:
                    body.clear()
            except HTTPError as exc:
                failures += 1
                if failures >= 3 or exc.code not in {429, 500, 502, 503, 504}:
                    raise
                delay = 2**failures
                if exc.code == 429:
                    self.interval *= 2
                    retry = exc.headers.get("Retry-After", "")
                    delay = max(
                        60,
                        self.interval,
                        int(retry)
                        if retry.isdecimal()
                        else (
                            parsedate_to_datetime(retry) - datetime.now(UTC)
                        ).total_seconds()
                        if retry
                        else 0,
                    )
                self.next_request = time.monotonic() + delay
            except (TimeoutError, ConnectionError, IncompleteRead, URLError):
                failures += 1
                if failures >= 3:
                    raise
                if expected is None:
                    body.clear()
                self.next_request = time.monotonic() + 2**failures


class Archive:
    def __init__(self, status=lambda **fields: None, reader=None):
        self.reader = reader or PacedReader()
        self.bytes = 0
        self.maps = {}
        self.status = status

    def fetch(self, url, cap, digest=None, size=None):
        protect()
        data = self.reader.fetch(url, cap)
        self.bytes += len(data)
        if size is not None and size != len(data):
            raise ValueError("unexpected archive object size")
        if digest and sha256(data).hexdigest() != digest:
            raise ValueError("archive object SHA-256 mismatch")
        return data

    def manifest(self, hour):
        base = f"{ROOT}/{hour[:10]}/{hour[11:]}"
        data = self.fetch(f"{base}/{hour}.manifest.json", 4_000_000)
        doc = json.loads(data)
        if doc["hour"] != hour.replace("T", "/") or doc["layout_check"] != "PASS":
            raise ValueError("unexpected hour or incomplete archive layout")
        pinned = {
            r["hour"]: r
            for r in json.loads((SOURCE / "gate_metadata.json").read_bytes())["hours"]
        }
        if (
            hour in pinned
            and sha256(data).hexdigest() != pinned[hour]["manifest_sha256"]
        ):
            raise ValueError("gate manifest changed")
        return base, doc

    def canonical(self, doc):
        spec = doc["canonical_token_map"]
        key = spec["sha256"]
        if key not in self.maps:
            path = spec["object"]
            if not path.startswith("v3.1/maps/canonical-tokens-") or ".." in path:
                raise ValueError("unexpected canonical map location")
            blob = self.fetch(f"{ROOT.removesuffix('/v3.1')}/{path}", 128_000_000, key)
            self.maps[key] = pq.read_table(
                pa.BufferReader(blob),
                columns=["market", "canonical_token", "complement_token"],
            )
        return self.maps[key]

    def file(self, base, desc):
        name = desc["file"]
        if Path(name).name != name or desc["size"] > 600_000_000:
            raise ValueError("unsafe archive file or memory limit exceeded")
        blob = self.fetch(f"{base}/{name}", desc["size"], desc["sha256"], desc["size"])
        return pq.ParquetFile(pa.BufferReader(blob))

    def hour(self, hour, ids):
        base, doc = self.manifest(hour)
        cids = pa.array(ids, type=pa.binary(32))
        shards = {f["file"]: f for f in doc["files"] if f["category"] == "sports"}
        selected = []
        for desc in shards.values():
            if desc["role"] != "lean":
                continue
            name = desc["file"]
            self.status(archive_hour=hour, file=name, network_bytes=self.bytes)
            with self.file(base, desc) as lean:
                # A condition column pass avoids decompressing all price/depth rows.
                indices = []
                for i in range(lean.num_row_groups):
                    protect()
                    markets = lean.read_row_group(
                        i, columns=["market"], use_threads=False
                    )["market"]
                    ix = pc.indices_nonzero(pc.is_in(markets, value_set=cids))
                    if len(ix):
                        indices.append((i, ix))
                if not indices:
                    continue
                companion = shards[name[:-8] + ".provenance.parquet"]
                with self.file(base, companion) as provenance:
                    selected.extend(select_pair(lean, provenance, indices))
        if not selected:
            return None, doc
        return pa.concat_tables(selected), doc


def select_pair(lean, prov, groups):
    """Check both row groups and each selected ordinal before assigning its receive sequence."""
    if lean.num_row_groups != prov.num_row_groups:
        raise ValueError("archive provenance group count mismatch")
    tables = []
    for i, ix in groups:
        protect()
        cols = lean.read_row_group(i, columns=list(FIELDS), use_threads=False)
        provenance = prov.read_row_group(
            i, columns=["row_ordinal", "sequence"], use_threads=False
        )
        if len(cols) != len(provenance):
            raise ValueError("archive provenance length mismatch")
        chosen = cols.take(ix)
        seq = provenance.take(ix)
        if not chosen["row_ordinal"].equals(seq["row_ordinal"]):
            raise ValueError("archive provenance ordinal mismatch")
        selected = chosen.append_column("sequence", seq["sequence"])
        timestamp = pc.cast(
            pc.cast(selected["timestamp"], pa.timestamp("ms", tz="UTC")), pa.int64()
        )
        received = pc.add(timestamp, pc.cast(selected["recv_lag_ms"], pa.int64()))
        if received.null_count or seq["sequence"].null_count:
            raise ValueError("missing receive clock or sequence")
        tables.append(selected.append_column("received_ms", received))
    return tables


def causal_window(table, start, canonical):
    """Start at a witnessed book before the signal history, end after all target valuations."""
    t = table["received_ms"]
    tbl = table.filter(pc.less(t, start + HOUR + 611_000))
    snapshot = pc.and_(
        pc.equal(tbl["asset_id"], int(canonical).to_bytes(32)),
        pc.equal(tbl["event_type"], "book"),
    )
    from .opening_history import ORDER, from_seed

    books = tbl.select(list(ORDER)).filter(snapshot)
    early = books.filter(pc.less_equal(books["received_ms"], start - MIN_HISTORY_MS))
    first = pc.min(books["received_ms"]).as_py()
    seed = None
    if len(early):
        latest = (
            early.sort_by([(field, "descending") for field in ORDER])
            .slice(0, 1)
            .to_pylist()[0]
        )
        seed = latest["received_ms"]
        tbl = from_seed(tbl, tuple(latest[field] for field in ORDER))
    return (
        tbl.sort_by(
            [
                ("received_ms", "ascending"),
                ("sequence", "ascending"),
                ("row_ordinal", "ascending"),
            ]
        ),
        seed,
        first,
    )


def row_iterator(table, canonical):
    from .opening_history import validate_book

    for batch in table.to_batches(max_chunksize=1500):
        for row in batch.to_pylist():
            if row["event_type"] == "book" and row["asset_id"] == canonical:
                validate_book(row)
            yield row


def primary_window(events, start):
    """Count by first one-cent move on the receive clock; a later detection can cross a boundary."""
    begin = start * 1_000_000
    early, late, selected = 0, 0, []
    for event in events:
        delta = event["t0_ns"] - begin
        if not 0 <= delta < HOUR * 1_000_000:
            continue
        primary = 40_000_000_000 <= delta < 3_000_000_000_000
        if primary != event["primary"]:
            raise ValueError("receipt-time primary cutoff differs from replay")
        if primary:
            selected.append(event)
        elif delta < 40_000_000_000:
            early += 1
        else:
            late += 1
    return selected, {
        "before_40s": early,
        "accepted": len(selected),
        "at_or_after_3000s": late,
    }


def mark_game(meta, cid, canon, table, start):
    canon_id = token(canon["canonical_token"])
    other = token(canon["complement_token"])
    if {canon_id, other} != set(meta["tokens"]):
        raise ValueError("archive canonical map does not agree with Gamma tokens")
    win, seed, first = causal_window(table, start, canon_id)
    hrows = win.filter(
        pc.and_(
            pc.greater_equal(win["received_ms"], start),
            pc.less(win["received_ms"], start + HOUR),
        )
    )
    updates = (
        pc.sum(
            pc.cast(
                pc.and_(
                    pc.equal(hrows["asset_id"], canon["canonical_token"]),
                    pc.is_in(
                        hrows["event_type"],
                        value_set=pa.array(["book", "price_change"]),
                    ),
                ),
                pa.int64(),
            )
        ).as_py()
        or 0
    )
    measured = replay_game(
        dict(meta, tokens=[canon_id, other]),
        frames(row_iterator(win, canon["canonical_token"]), cid, canon_id),
    )
    events, cutoff = primary_window(measured["events"], start)
    filled = [
        e["cells"]["5/50"] for e in events if e["cells"]["5/50"]["entry"] == "filled"
    ]
    valued = [c["net_mid"] for c in filled if c["net_mid"] is not None]
    return dict(
        market_id=meta["market_id"],
        slug=meta["slug"],
        canonical_token=canon_id,
        rows=len(hrows),
        canonical_updates=updates,
        seed_ms=seed,
        warmup_covered=seed is not None,
        cutoff=cutoff,
        first_book_ms=first,
        initial_book=bool(first is not None and first <= start),
        events=len(events),
        filled=len(filled),
        valued=len(valued),
        net_mid_usd=sum(valued),
        event_bbo_checked=sum(e["bbo_match"] is not None for e in events),
        event_bbo_matched=sum(e["bbo_match"] is True for e in events),
        bbo_rows=measured["bbo_rows"],
        bbo_matches=measured["bbo_matches"],
    )


def pairs_for(arc, doc, ids):
    cmap = arc.canonical(doc)
    selected = cmap.filter(
        pc.is_in(cmap["market"], value_set=pa.array(list(ids), type=pa.binary(32)))
    )
    pairs = {r["market"]: r for r in selected.to_pylist()}
    if len(pairs) != len(selected):
        raise ValueError("duplicate canonical map entry")
    return pairs


def run_hour(hour, universe, arc, warmup_hours=1, *, max_extra_hours=0):
    if not 1 <= warmup_hours <= 24 or not 0 <= max_extra_hours <= 24 - warmup_hours:
        raise ValueError("total opening history must be between 1 and 24 hours")
    start = ms(hour)
    ids = {
        bytes.fromhex(s.removeprefix("0x")): universe["markets"][s]
        for s in universe["hours"][hour]
    }
    if not ids:
        raise ValueError("empty candidate universe")
    before, count = arc.bytes, len(ids)
    inputs = []
    observed_pairs = []
    for offset in range(-warmup_hours, 2):
        h = nearby(hour, offset)
        table, doc = arc.hour(h, list(ids))
        if max_extra_hours:
            from .opening_history import check_partition

            check_partition(doc, h)
        if offset == 0:
            mapping = pairs_for(arc, doc, ids)
        if table is not None:
            if offset == 1:
                table = table.filter(
                    pc.less(table["received_ms"], start + HOUR + 611_000)
                )
            if max_extra_hours and offset != 0 and len(table):
                seen = pc.unique(table["market"]).to_pylist()
                observed_pairs.append((h, seen, pairs_for(arc, doc, seen)))
            inputs.append(table)
    if not inputs:
        raise ValueError("no archive rows for any candidate")
    all_rows = pa.concat_tables(inputs)
    changed_pair = {}
    for h, seen, pairs in observed_pairs:
        for cid in seen:
            if (
                cid not in pairs
                or cid not in mapping
                or (pairs[cid]["canonical_token"], pairs[cid]["complement_token"])
                != (mapping[cid]["canonical_token"], mapping[cid]["complement_token"])
            ):
                changed_pair[cid] = (
                    f"canonical pair unavailable or inconsistent in archive partition {h}"
                )
    opening_audit = None
    if max_extra_hours:
        from .opening_history import extend_opening_history

        extra, opening_audit = extend_opening_history(
            arc,
            hour,
            all_rows,
            {cid: rec for cid, rec in mapping.items() if cid not in changed_pair},
            warmup_hours=warmup_hours,
            max_extra_hours=max_extra_hours,
        )
        if extra is not None and len(extra):
            all_rows = pa.concat_tables([extra, all_rows])
    present = set(pc.unique(all_rows["market"]).to_pylist())
    results = []
    problems = {}
    for cid, meta in ids.items():
        if cid not in present:
            continue
        if cid in changed_pair:
            problems[meta["slug"]] = changed_pair[cid]
            continue
        rows = all_rows.filter(pc.equal(all_rows["market"], cid))
        if cid not in mapping:
            problems[meta["slug"]] = "missing canonical map entry"
            continue
        try:
            results.append(mark_game(meta, cid, mapping[cid], rows, start))
        except (ValueError, KeyError) as exc:
            problems[meta["slug"]] = str(exc)
    totals = {
        k: sum(r[k] for r in results)
        for k in (
            "rows",
            "events",
            "filled",
            "valued",
            "net_mid_usd",
            "event_bbo_checked",
            "event_bbo_matched",
        )
    }
    absent_initial = [
        r["slug"] for r in results if r["canonical_updates"] and not r["initial_book"]
    ]
    return dict(
        version=HISTORY_VERSION if max_extra_hours else VERSION,
        hour=hour,
        missing_warmup=[
            r["slug"]
            for r in results
            if r["canonical_updates"] and not r["warmup_covered"]
        ],
        max_extra_hours=max_extra_hours,
        opening_audit=opening_audit,
        cutoff={
            k: sum(r["cutoff"][k] for r in results)
            for k in ("before_40s", "accepted", "at_or_after_3000s")
        },
        universe_count=count,
        warmup_hours=warmup_hours,
        observed_markets=len(present),
        markets=results,
        input_bytes=arc.bytes - before,
        missing_initial=absent_initial,
        read_errors=problems,
        totals=totals,
        expected_mid_usd=EXPECTED[hour],
        delta_mid_usd=totals["net_mid_usd"] - EXPECTED[hour],
        all_fills_valued=totals["valued"] == totals["filled"],
    )


def gate_summary(reports, universe, version=VERSION, *, registered_ids=None):
    """Compare all registered hours and keep data quality independent of P&L."""
    hours_seen = [h for h in HOURS if h in reports]
    totals = {
        field: sum(reports[h]["totals"][field] for h in hours_seen)
        for field in ("events", "filled", "valued", "net_mid_usd", "event_bbo_matched")
    }
    archive_hours = universe.get("archive_hours", {})
    problems = {}
    rows = []
    for hour in hours_seen:
        rep = reports[hour]
        items = []
        if rep.get("version") != version or rep["hour"] != hour:
            raise ValueError("incompatible or mismatched hour report")
        if rep["read_errors"]:
            items.append("market_read_errors")
        if rep["missing_initial"]:
            items.append("missing_opening_depth")
        if version == HISTORY_VERSION:
            if rep["missing_warmup"]:
                items.append("insufficient_prehour_history")
            if (rep.get("opening_audit") or {}).get("unresolved_markets", 0):
                items.append("opening_history_incomplete")
        if not rep["all_fills_valued"]:
            items.append("missing_10_minute_valuation")
        if registered_ids is not None:
            required = set(registered_ids[hour])
        elif hour in archive_hours:
            required = {
                str(universe["markets"][cid]["market_id"])
                for cid in archive_hours[hour]
            }
        else:
            required = None
        if required is None:
            items.append("independent_archive_universe_pending")
        else:
            observed = {str(m["market_id"]) for m in rep["markets"] if m["rows"]}
            # Archive partitions by exchange timestamps; report rows by receipt.
            # Any one-sided difference remains auditable before a reproduction pass.
            if required != observed:
                items.append("archive_universe_differs")
        if items:
            problems[hour] = items
        rows.append(
            dict(
                hour=hour,
                independent=rep["totals"],
                expected_mid_usd=EXPECTED[hour],
                difference_usd=rep["delta_mid_usd"],
                cutoff=rep.get("cutoff"),
            )
        )
    controls = dict(events=99, filled=65, net_mid_usd=353)
    bbo_fraction = (
        totals["event_bbo_matched"] / totals["events"] if totals["events"] else None
    )
    matches = (
        totals["events"] == 99
        and totals["filled"] == 65
        and abs(totals["net_mid_usd"] - 353) <= 353 * 0.03
    )
    full = len(hours_seen) == len(HOURS)
    if not full:
        verdict = "in_progress"
    elif problems:
        verdict = "incomplete"
    elif matches and bbo_fraction is not None and bbo_fraction >= 0.97:
        verdict = "reproduced"
    else:
        verdict = "mismatch"
    return dict(
        hours_computed=len(hours_seen),
        hours_required=len(HOURS),
        per_hour=rows,
        totals=totals,
        controls=controls,
        bbo_fraction=bbo_fraction,
        gaps=problems,
        comparison=verdict,
    )


def summary(universe, directory=None, run_spec=None):
    folder = directory if directory is not None else OUT
    version = HISTORY_VERSION if run_spec is not None else VERSION
    reports = {
        h: json.loads(p.read_bytes())
        for h in HOURS
        if (p := folder / (h + ".json")).exists()
    }
    outcome = gate_summary(
        reports,
        universe,
        version,
        registered_ids=run_spec["registered_market_ids"] if run_spec else None,
    )
    outcome["series"] = folder.name if run_spec is not None else "baseline"
    for hour, doc in reports.items():
        ident = doc.get("input_identity")
        issues = []
        if not ident:
            issues.append("legacy_unsigned_result")
        else:
            content = dict(doc)
            digest = content.pop("result_sha256", None)
            if digest != json_hash(content):
                issues.append("result_checksum_mismatch")
            if run_spec is None:
                code = ident.get("code")
                if (
                    not isinstance(code, dict)
                    or json_hash(code) != BASELINE_CODE_HASH
                    or ident
                    != identity(hour, universe, doc.get("warmup_hours", 1), code)
                ):
                    issues.append("baseline_input_mismatch")
            elif (
                ident != run_spec["identity_by_hour"][hour]
                or doc.get("warmup_hours") != ident.get("warmup_hours")
                or doc.get("max_extra_hours") != ident.get("max_extra_hours")
            ):
                issues.append("history_input_mismatch")
        if issues:
            outcome["gaps"].setdefault(hour, []).extend(issues)
    if outcome["hours_computed"] == len(HOURS) and outcome["gaps"]:
        outcome["comparison"] = "incomplete"
    return outcome


def json_hash(value):
    return sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def scorer_hashes(*, history=False):
    root = SOURCE.parents[1]
    paths = [
        SOURCE / "hours.py",
        SOURCE / "frames.py",
        SOURCE / "preflight.py",
        SOURCE / "one_market.py",
        root / "latency/nhl/replay.py",
        root / "pmlab/fees.py",
        root / "pmlab/stats.py",
    ]
    if history:
        paths.append(SOURCE / "opening_history.py")
    return {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in paths}


def identity(hour, universe, warmup, code, max_extra_hours=0):
    extra = {"max_extra_hours": max_extra_hours} if max_extra_hours else {}
    return dict(
        **extra,
        version=HISTORY_VERSION if max_extra_hours else VERSION,
        hour=hour,
        archive_revision=REVISION,
        warmup_hours=warmup,
        protocol_sha256=PROTOCOL_HASH,
        markets_sha256=json_hash(
            {i: universe["markets"][i] for i in sorted(universe["hours"][hour])}
        ),
        archive_conditions_sha256=json_hash(
            sorted(universe.get("archive_hours", {}).get(hour, []))
        ),
        code=code,
    )


def seal(result, identity):
    content = {**result, "input_identity": identity}
    return {**content, "result_sha256": json_hash(content)}


def checkpoint(path, ident, universe):
    if not path.exists():
        return False
    doc = json.loads(path.read_bytes())
    digest = doc.pop("result_sha256", None)
    if not digest or json_hash(doc) != digest or doc.get("input_identity") != ident:
        raise ValueError(
            "previous result has incompatible or unverified inputs; preserve it for review"
        )
    hour = ident["hour"]
    if gate_summary({hour: doc}, universe, ident.get("version", VERSION))["gaps"]:
        raise ValueError(
            "verified result has incomplete coverage; review seed or universe before retrying"
        )
    return True


def history_spec(universe, warmup, extra, code):
    if not 1 <= warmup < 24 or not 1 <= extra <= 24 - warmup:
        raise ValueError(
            "extended history requires 1 to 24 total hours including warmup"
        )
    return dict(
        version=HISTORY_VERSION,
        registered_market_ids={
            h: sorted(
                str(universe["markets"][cid]["market_id"])
                for cid in universe["archive_hours"][h]
            )
            for h in HOURS
        },
        identity_by_hour={h: identity(h, universe, warmup, code, extra) for h in HOURS},
    )


def series_id(spec):
    return "history-" + json_hash(spec)


def series_dir(spec):
    return OUT / "runs" / series_id(spec)


def load_series(name):
    import re

    if not re.fullmatch(r"history-[a-f0-9]{64}", name):
        raise ValueError("invalid history run ID")
    folder = OUT / "runs" / name
    spec = json.loads((folder / "run.json").read_bytes())
    if (
        spec.get("version") != HISTORY_VERSION
        or name != series_id(spec)
        or set(spec["identity_by_hour"]) != set(HOURS)
    ):
        raise ValueError("history run manifest does not match its ID")
    return folder, spec


def reserve_series(spec):
    folder = series_dir(spec)
    folder.mkdir(exist_ok=True, parents=True)
    manifest = folder / "run.json"
    if manifest.exists():
        if json.loads(manifest.read_bytes()) != spec:
            raise ValueError("existing history run has different inputs")
    else:
        if any(folder.iterdir()):
            raise ValueError("unidentified files in new history run directory")
        write_json(manifest, spec)
    return folder


def select_problem_hours(universe):
    baseline = summary(universe)
    selected = []
    for row in baseline["per_hour"]:
        h = row["hour"]
        numbers = row["independent"]
        if (
            h in baseline["gaps"]
            or abs(row["difference_usd"]) > 0.03 * abs(row["expected_mid_usd"])
            or (
                numbers["events"]
                and numbers["event_bbo_matched"] / numbers["events"] < 0.97
            )
        ):
            selected.append(h)
    if not selected and baseline["comparison"] == "mismatch":
        return [row["hour"] for row in baseline["per_hour"]]
    return selected


def prepare_baseline_runtime(folder):
    # Only the original scorer, its imported modules and public metadata are needed.
    files = [
        "latency/book_gate/" + name
        for name in (
            "hours.py",
            "frames.py",
            "one_market.py",
            "preflight.py",
            "state.py",
            "gate_metadata.json",
            "universe.json",
        )
    ] + [
        "latency/nhl/replay.py",
        "latency/tape_sweep/fetch.py",
        "latency/run.py",
        "latency/clock_quality.py",
        "pmlab/__init__.py",
        "pmlab/fees.py",
        "pmlab/stats.py",
    ]
    root = SOURCE.parents[1]
    for name in files:
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            subprocess.check_output(
                ["git", "show", f"{BASELINE_COMMIT}:{name}"], cwd=root
            )
        )
    (folder / "latency/__init__.py").touch()
    (folder / "latency/data").symlink_to(DATA.resolve(), target_is_directory=True)


def baseline_pending(hours, folder, universe, warmup):
    completed = summary(universe, folder)
    pending = []
    for hour in hours:
        path = folder / (hour + ".json")
        if not path.exists():
            pending.append(hour)
            continue
        issues = completed["gaps"].get(hour, [])
        if "legacy_unsigned_result" in issues:
            if (
                hour != HOURS[0]
                or sha256(path.read_bytes()).hexdigest() != BASELINE_LEGACY_SHA
            ):
                raise ValueError(
                    f"{hour}: unsigned baseline result did not match the retained first hour"
                )
        else:
            doc = json.loads(path.read_bytes())
            if (
                doc.get("version") != VERSION
                or doc.get("warmup_hours") != warmup
                or {"result_checksum_mismatch", "baseline_input_mismatch"}.intersection(
                    issues
                )
            ):
                raise ValueError(
                    f"{hour}: existing baseline evidence has different or damaged inputs"
                )
        print(
            hour,
            "retained with unresolved evidence" if issues else "verified complete",
            flush=True,
        )
    return pending


def resume_baseline(args):
    if args.warmup_hours != 1:
        raise ValueError("the frozen baseline used one warmup hour")
    with tempfile.TemporaryDirectory(prefix="polymarket-book-gate-") as runtime:
        folder = Path(runtime)
        prepare_baseline_runtime(folder)
        frozen = json.loads((folder / "latency/book_gate/universe.json").read_bytes())
        if json.loads(args.universe.read_bytes()) != frozen:
            raise ValueError(
                "baseline requires the universe pinned at its original commit"
            )
        if args.summary:
            options = ["--summary"]
        else:
            todo = baseline_pending(args.hour or HOURS, OUT, frozen, args.warmup_hours)
            if not todo:
                return
            options = ["--mib-s", str(args.mib_s)]
            for hour in todo:
                options.extend(["--hour", hour])
        print(f"frozen baseline {BASELINE_COMMIT}", file=sys.stderr, flush=True)
        subprocess.run(
            [sys.executable, "-m", "latency.book_gate.hours", *options],
            cwd=folder,
            check=True,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--universe", type=Path, default=SOURCE / "universe.json")
    parser.add_argument("--hour", choices=HOURS, action="append")
    parser.add_argument(
        "--summary",
        action="store_true",
        help="report aggregate, missing evidence and frozen controls without fetching",
    )
    parser.add_argument(
        "--warmup-hours", type=int, default=1, choices=range(1, 25), metavar="N"
    )
    parser.add_argument(
        "--mib-s",
        type=float,
        default=1.5,
        help="maximum MiB/s per transfer; active NHL capture caps it at 0.375 MiB/s",
    )
    parser.add_argument(
        "--history-hours",
        type=int,
        choices=range(1, 24),
        metavar="N",
        help="maximum additional contiguous archive hours for missing book seeds",
    )
    parser.add_argument(
        "--run-id",
        help="read a specific immutable history series with --summary; the default summary is the baseline",
    )
    parser.add_argument(
        "--retry-problems",
        action="store_true",
        help="select only completed baseline hours with missing evidence or differing controls",
    )
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="resume the original worker using its frozen Git revision",
    )
    args = parser.parse_args()
    closure = OUT / "closed.json"
    if not args.summary and closure.exists():
        parser.exit(0, "C-6(a) closed after the accepted first hour.\n")
    if args.baseline and (args.history_hours or args.run_id or args.retry_problems):
        parser.error("--baseline cannot be combined with history series options")
    if args.baseline:
        resume_baseline(args)
        return
    universe = (
        {} if args.run_id and args.summary else json.loads(args.universe.read_bytes())
    )
    if args.run_id and not args.summary:
        parser.error("--run-id is for reading recorded runs")
    if args.retry_problems and (args.hour or args.summary):
        parser.error("--retry-problems cannot be combined with --hour or --summary")
    if args.summary:
        if args.run_id and args.history_hours:
            parser.error("choose --run-id or --history-hours")
        if args.run_id:
            folder, spec = load_series(args.run_id)
            report = summary(universe, folder, spec)
        elif args.history_hours:
            spec = history_spec(
                universe,
                args.warmup_hours,
                args.history_hours,
                scorer_hashes(history=True),
            )
            report = summary(universe, series_dir(spec), spec)
        else:
            report = summary(universe)
            if closure.is_file():
                report["coordinator_scope"] = json.loads(closure.read_bytes())["state"]
        print(json.dumps(report, indent=2))
        return
    if args.history_hours is None:
        if args.retry_problems:
            parser.error("--retry-problems requires --history-hours N")
        # Compatibility with the installed launchd job and its original argument list.
        resume_baseline(args)
        return
    extra = args.history_hours
    hours = (
        select_problem_hours(universe) if args.retry_problems else args.hour or HOURS
    )
    if not hours:
        print("No completed baseline hour selected for review.")
        return
    OUT.mkdir(exist_ok=True, parents=True)
    with (OUT / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.exit(
                75,
                "Archive extraction is already running; both generations share one lock.\n",
            )
        spec = history_spec(
            universe, args.warmup_hours, extra, scorer_hashes(history=True)
        )
        folder = reserve_series(spec)
        print("history run", folder.name, flush=True)

        def progress(**fields):
            state = dict(
                version=HISTORY_VERSION,
                series=folder.name,
                checked_ms=time.time_ns() // 1_000_000,
                **fields,
            )
            write_json(folder / "status.json", state)
            # The baseline statuses and checkpoint files remain in their own directory.
            write_json(OUT / "history-status.json", state)

        reader = PacedReader(args.mib_s)
        for hour in hours:

            def update(**fields):
                progress(state="running", target_hour=hour, pid=os.getpid(), **fields)

            ident = spec["identity_by_hour"][hour]
            arc = Archive(update, reader)
            update()
            path = folder / (hour + ".json")
            try:
                if checkpoint(path, ident, universe):
                    print(hour, "verified existing result", flush=True)
                    continue
                result = run_hour(
                    hour, universe, arc, args.warmup_hours, max_extra_hours=extra
                )
            except Exception as exc:
                progress(
                    state="failed",
                    target_hour=hour,
                    reason=f"{type(exc).__name__}: {exc}",
                    network_bytes=arc.bytes,
                )
                raise
            write_json(path, seal(result, ident))
            print(hour, json.dumps(result["totals"]), flush=True)
        write_json(folder / "comparison.json", summary(universe, folder, spec))
        progress(state="finished", hours=hours)


if __name__ == "__main__":
    main()
