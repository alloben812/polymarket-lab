"""Publish the dated Spotify book-coverage projection from sealed local segments."""

from contextlib import suppress
import fcntl
import gzip
from hashlib import sha256
import json
import zlib

import zstandard

from .annual_signals import atomic, universe
from .recorder import entries, raw
from .spotify_gap_0832 import CATALOG, TWO_DAYS, audit_session


def groups(roster, starts):
    result = {}
    for role in ("headline", "side"):
        ids = {cid for cid, market in roster.items() if market["role"] == role}
        times = [starts[c] + TWO_DAYS for c in ids & (starts or {}).keys()]
        result[role] = dict(
            registered=len(ids),
            valid=len(times) if starts is not None else None,
            first_48h_ns=min(times, default=None),
            all_48h_ns=max(times, default=None),
        )
    return result


def measure(root, scans, roster, cohort_digest):
    home = root / "recorder"
    if not scans:
        raise ValueError("no_sealed_segments")
    latest = scans[-1]
    session = latest["session"]
    cutoff = latest["confirmed_ns"]
    base = dict(session_start_ns=session, sealed_through_ns=cutoff)
    gap = latest["end_reason"] if latest["end_reason"] != "rotate" else None
    gaps = home / "gaps.jsonl"
    if gaps.exists():
        for line in gaps.read_bytes().splitlines():
            event = json.loads(line)
            if event["since_ns"] >= session:
                gap = event["reason"]
    if gap:
        return dict(**base, state="gap", reason=gap, groups=groups(roster, {}))
    if not cutoff:
        raise ValueError("no_confirmed_receipt")

    current = [s for s in scans if s["session"] == session]
    if current[0]["header_ns"] != session:
        raise ValueError("missing_session_start")
    if any(s["universe"] != latest["universe"] for s in current):
        raise ValueError("universe_changed_inside_session")
    # Reuse the existing immutable segment hashes. Any replaced or missing input
    # invalidates the cached prefix. Check continuity even if replay is cached.
    for left, right in zip(current, current[1:]):
        if left["end_reason"] != "rotate" or left["confirmed_ns"] != right["header_ns"]:
            raise ValueError("missing_or_discontinuous_segment")
    hashes = [s["sha256"] for s in current]
    path = root / "annual-index-v1" / "spotify-book-resume-v1.json.gz"
    resume = {}
    skip = 0
    with suppress(
        FileNotFoundError,
        ValueError,
        EOFError,
        gzip.BadGzipFile,
        zlib.error,
        KeyError,
        TypeError,
    ):
        cache = json.loads(gzip.decompress(path.read_bytes()))
        prefix = cache["segments"]
        if (
            cache["cohort"] == cohort_digest
            and prefix
            and hashes[: len(prefix)] == prefix
            and cache["replay_sha256"] == sha256(raw(cache["replay"])).hexdigest()
            and cache["replay"]["session"] == session
            and cache["replay"]["confirmed"] == current[len(prefix) - 1]["confirmed_ns"]
        ):
            resume = cache["replay"]
            skip = len(prefix)
    if skip < len(current):
        pending = current[skip:]
        first = home / "segments" / pending[0]["file"]
        kind, _, _, header = next(entries(first))
        if kind != "header":
            raise ValueError("missing_header")
        subscribed = {m["condition_id"] for m in universe(home, header).markets}
        active = {cid: m for cid, m in roster.items() if cid in subscribed}
        names = [s["file"].split(".")[0] for s in pending]
        audit_session(names, active, home=home, resume=resume)
        if resume["confirmed"] != cutoff:
            raise ValueError("sealed_cutoff_mismatch")
        cache = dict(
            cohort=cohort_digest,
            segments=hashes,
            replay=resume,
            replay_sha256=sha256(raw(resume)).hexdigest(),
        )
        atomic(path, gzip.compress(raw(cache), compresslevel=1, mtime=0))
    # A pair is measured only after both direct observations. An invalid YES
    # loses its timer in audit_session; a later valid update seeds it anew.
    starts = {
        cid: max(when, resume["first_no"][cid])
        for cid, when in resume["known_since"].items()
        if cid in resume["first_no"]
    }
    return dict(**base, state="ok", reason=None, groups=groups(roster, starts))


def publish(root, scans, catalog=CATALOG):
    path = root / "spotify-continuity.json"
    latest = scans[-1] if scans else {}
    cutoff = latest.get("confirmed_ns")
    with (root / "annual-review.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        # A slower earlier refresh must not supersede an already published seal.
        if scans and path.exists():
            with suppress(ValueError, TypeError, KeyError, FileNotFoundError):
                previous = json.loads(path.read_bytes())
                prior_head = previous["last_segment_start_ns"]
                if (
                    isinstance(prior_head, int)
                    and prior_head > latest["header_ns"]
                    and (
                        root / "recorder/segments" / f"{prior_head:020d}.jsonl.zst"
                    ).is_file()
                ):
                    return previous
        roster = {}
        try:
            source = catalog.read_bytes()
            roster = {
                m["condition_id"]: m
                for m in json.loads(gzip.decompress(source))["markets"]
                if m["family"] == "spotify_wrapped"
            }
            if not roster:
                raise ValueError("no_registered_spotify_markets")
            row = measure(root, scans, roster, sha256(source).hexdigest())
        except (
            OSError,
            EOFError,
            KeyError,
            ValueError,
            StopIteration,
            zlib.error,
            zstandard.ZstdError,
        ) as e:
            row = dict(
                state="unavailable",
                reason=str(e) or type(e).__name__,
                session_start_ns=latest.get("session"),
                sealed_through_ns=cutoff,
                groups=groups(roster, None) if roster else {},
            )
        row["last_segment_start_ns"] = latest.get("header_ns")
        atomic(path, raw(row) + b"\n")
        return row
