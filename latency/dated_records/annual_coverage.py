"""Audit the annual cohort before/after the dedicated WS start, using sealed local files only."""

from collections import Counter, defaultdict
from datetime import UTC, datetime
from hashlib import sha256, file_digest
import gzip
import json
from pathlib import Path

import zstandard

from latency.rewards.capture import records
from .recorder import ROOT, entries, raw

CATALOG = Path(__file__).with_name("catalog-20261201T002203Z.json.gz")
START = int(datetime(2026, 11, 30, 20, 45, tzinfo=UTC).timestamp() // 60)
STOP = int(datetime(2026, 12, 1, 1, 5, tzinfo=UTC).timestamp() // 60)
S = 10**9


def stamp(ns):
    if ns is None:
        return None
    return (
        datetime.fromtimestamp(ns // S, UTC).strftime("%Y-%m-%dT%H:%M:%S")
        + f".{ns % S:09d}Z"
    )


def digest(p):
    with p.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def group(sets, id_set):
    values = [v for k, v in sets.items() if k in id_set]
    return dict(
        markets=len(values),
        first_utc=stamp(min(values, default=None)),
        last_first_utc=stamp(max(values, default=None)),
    )


def ws_coverage(home, scope):
    witnessed = defaultdict(dict)
    sessions = {}
    files = []
    first_rx = None
    for p in sorted((home / "segments").glob("*.jsonl.zst")):
        if int(p.name.split(".")[0]) >= STOP * 60 * S:
            continue
        header = None
        ending = None
        for typ, wall, _, payload in entries(p):
            if typ == "header":
                header = payload
                if "markets" in header:
                    markets = header["markets"]
                else:
                    ref = header["market_sha256"]
                    markets = json.loads(
                        zstandard.ZstdDecompressor().decompress(
                            (home / "universes" / (ref + ".json.zst")).read_bytes()
                        )
                    )
                if sha256(raw(markets)).hexdigest() != header["market_sha256"]:
                    raise ValueError("recorded membership checksum mismatch")
                if {
                    m["condition_id"] for m in markets if m["study"] == "RND2-02"
                } != scope.keys():
                    raise ValueError("annual cohort changed")
                for m in markets:
                    if (
                        m["condition_id"] in scope
                        and m["tokens"] != scope[m["condition_id"]]["tokens"]
                    ):
                        raise ValueError("outcome tokens changed")
                session = header["session"]
                current = sessions.setdefault(session, {})
            elif typ == "end":
                ending = payload
            elif typ in ("frame", "heartbeat") and wall < STOP * 60 * S:
                if first_rx is None:
                    first_rx = wall
                if typ == "frame":
                    for e in payload:
                        kind, index = e[:2]
                        m = markets[index // 2]
                        cid = m["condition_id"]
                        if cid not in scope or kind not in ("s", "m", "b", "t"):
                            continue
                        if kind == "s":
                            if m["outcomes"][index % 2].casefold() != "yes":
                                raise ValueError("unexpected seed side")
                            current.setdefault(cid, wall)
                        witnessed[kind].setdefault(cid, wall)
        if header is None or ending is None:
            raise ValueError("invalid recording")
        files.append([p.name, digest(p)])
    if not files:
        raise ValueError("no sealed recordings")
    return first_rx, witnessed, sessions, files


def reward_coverage(root, scope, ws_start):
    sets = defaultdict(dict)
    samples = defaultdict(Counter)
    sign = sha256()
    count = 0
    for minute in range(START, STOP):
        file = root / "minutes" / f"{minute}.jsonl.zst"
        if not file.exists():
            continue
        seen = defaultdict(dict)
        row = {}
        with records(file) as frame:
            for row in frame:
                if row["type"] != "books":
                    continue
                t = row["received_ms"] * 10**6
                if t >= STOP * 60 * S:
                    continue
                phase = "before_ws" if t < ws_start else "after_ws"
                for book in row["books"]:
                    cid = book["market"]
                    if cid not in scope or book["asset_id"] not in scope[cid]["tokens"]:
                        continue
                    if not all(
                        isinstance(book.get(side), list) for side in ("asks", "bids")
                    ):
                        continue
                    seen[phase, cid].setdefault(book["asset_id"], t)
            if (
                row["type"] != "end"
                or row["minute"] != minute
                or not row.get("finished_ms")
            ):
                raise ValueError("invalid C12 seal")
        for (phase, cid), pair in seen.items():
            if len(pair) == 2:
                sets[phase].setdefault(cid, max(pair.values()))
                samples[phase][cid] += 1
        sign.update(f"{minute}:{digest(file)}\n".encode())
        count += 1
    return (
        sets,
        samples,
        dict(
            first_minute_utc=stamp(START * 60 * S),
            minute_files=count,
            expected_minute_files=STOP - START,
            files_digest_sha256=sign.hexdigest(),
        ),
    )


def audit(root=ROOT):
    doc = json.loads(gzip.decompress(CATALOG.read_bytes()))
    scope = {r["condition_id"]: r for r in doc["markets"] if r["study"] == "RND2-02"}
    first, ws, sessions, files = ws_coverage(root / "recorder", scope)
    prior, samples, c12_proof = reward_coverage(root.parent / "rewards", scope, first)

    def table(ids):
        ids = set(ids)
        ws_depth = ids & ws["s"].keys()
        direct_after = ids & prior["after_ws"].keys()
        direct_before = ids & prior["before_ws"].keys()
        return dict(
            markets=len(ids),
            post_ws_sources=dict(
                both_c12_and_ws=len(direct_after & ws_depth),
                only_ws_yes_depth_no_direct_full_no=len(ws_depth - direct_after),
                only_c12_paired=len(direct_after - ws_depth),
                neither=len(ids - ws_depth - direct_after),
            ),
            c12_direct_market_in_both_phases=len(direct_before & direct_after),
            outcome_tokens=2 * len(ids),
            c12_direct_both_tokens={
                k: {
                    **group(prior[k], ids),
                    "paired_market_minutes": sum(samples[k][c] for c in ids),
                }
                for k in ("before_ws", "after_ws")
            },
            ws_direct_yes_depth=group(ws["s"], ids),
            ws_direct_no_top=group(ws["m"], ids),
            ws_direct_no_bbo_without_size=group(ws["b"], ids),
            ws_print_market_count=len(ids & ws["t"].keys()),
            ws_full_no_depth_markets=0,
            seeded_in_last_ws_session=group(sessions[max(sessions)], ids),
        )

    events = {}
    summaries = {}
    for f in sorted({r["family"] for r in scope.values()}):
        subset = {c: r for c, r in scope.items() if r["family"] == f}
        summaries[f] = {}
        for role in ("headline", "side"):
            selected = {c: r for c, r in subset.items() if r["role"] == role}
            event_slugs = {r["event_slug"] for r in selected.values()}
            row = table(selected)
            row["events"] = len(event_slugs)
            row["events_with_ws_yes_seed"] = len(
                {selected[c]["event_slug"] for c in ws["s"].keys() & selected.keys()}
            )
            for phase in ("before_ws", "after_ws"):
                row["c12_direct_both_tokens"][phase]["events"] = len(
                    {
                        selected[c]["event_slug"]
                        for c in prior[phase].keys() & selected.keys()
                    }
                )
            summaries[f][role] = row
            for slug in sorted(event_slugs):
                events[slug] = dict(
                    family=f,
                    role=role,
                    **table(c for c, r in selected.items() if r["event_slug"] == slug),
                )
    history = {}
    latest = sessions[max(sessions)]
    for role in ("headline", "side"):
        times = [
            at
            for cid, at in latest.items()
            if scope[cid]["family"] == "spotify_wrapped" and scope[cid]["role"] == role
        ]
        history[role] = dict(
            markets_with_seed=len(times),
            first_seed_utc=stamp(min(times)),
            last_first_seed_utc=stamp(max(times)),
            earliest_48h_for_one_if_uninterrupted=stamp(min(times) + 48 * 3600 * S),
            earliest_48h_for_all_observed_if_uninterrupted=stamp(
                max(times) + 48 * 3600 * S
            ),
        )
    return dict(
        catalog_sha256=digest(CATALOG),
        stop_exclusive_utc=stamp(STOP * 60 * S),
        first_dedicated_ws_receive_utc=stamp(first),
        ws_sessions=[stamp(s) for s in sorted(sessions)],
        sealed_ws_files=files,
        c12=c12_proof,
        source_phase="Before/after dedicated WS's first locally received frame, not a publication time.",
        book_observation_basis="C12 saved each YES and NO book independently within the same minute, possibly in separate batches. WS directly saved YES L2 and NO top; full NO levels were derived by a mirror.",
        spotify_conditional_48h=history,
        families=summaries,
        events=events,
    )


if __name__ == "__main__":
    print(json.dumps(audit(), sort_keys=True, indent=2))
