"""Index headline trade messages from immutable dated-records segments, entirely offline."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import zstandard

from .recorder import Universe, entries, raw
from .storage_hour import digest

HEADLINES = {
    "year_in_search": "1-searched-person-on-google-this-year-20260717214320563",
    "spotify_wrapped": "top-spotify-artist-2026",
    "time_poy": "time-person-of-the-year-2026",
}
THRESHOLD = Decimal("0.90")


def universe(home, head):
    rows = head.get("markets")
    if rows is None:
        sha = head["market_sha256"]
        if len(sha) != 64 or not all(c in "0123456789abcdef" for c in sha):
            raise ValueError("invalid universe digest")
        rows = json.loads(
            zstandard.ZstdDecompressor().decompress(
                (home / "universes" / (sha + ".json.zst")).read_bytes(),
                max_output_size=12 << 20,
            )
        )
    u = Universe(rows)
    if u.digest != head["market_sha256"]:
        raise ValueError("universe digest mismatch")
    return u


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def extract(home, path, sha):
    prints = []
    subscriptions = []
    first = last = None
    for typ, wall, _, payload in entries(path):
        if typ == "header":
            u = universe(home, payload)
            head_ns = wall
            previous_receive = payload.get("last_confirmed_ns")
            session = payload["session"]
            targets = {}
            for i, token in enumerate(u.ids):
                m = u.markets[u.market_index[i]]
                family = m["family"]
                if HEADLINES.get(family) != m["event_slug"]:
                    continue
                label = m["outcomes"][m["tokens"].index(token)].casefold()
                if label not in ("yes", "no"):
                    raise ValueError("unbound headline outcome")
                targets[i] = (family, m["condition_id"], token, label)
        elif typ == "subscribe":
            subscriptions.extend([u.ids[i], wall] for i in payload if i in targets)
        elif typ in ("frame", "heartbeat"):
            first = wall if first is None else first
            last = wall
            if typ == "frame":
                for j, e in enumerate(payload):
                    if e[0] != "t" or e[1] not in targets:
                        continue
                    family, cid, token, label = targets[e[1]]
                    p = Decimal(e[4])
                    prints.append(
                        dict(
                            family=family,
                            cid=cid,
                            asset=token,
                            outcome=label,
                            side=e[3],
                            price=e[4],
                            yes_price=str(p if label == "yes" else 1 - p),
                            size=e[5],
                            venue_ms=e[2],
                            recv_ns=wall,
                            frame_event=j,
                            file=path.name,
                        )
                    )
        elif typ == "end":
            end = payload
            footer_ns = wall
    if typ != "end":
        raise ValueError("missing seal")
    return dict(
        file=path.name,
        sha256=sha,
        universe=u.digest,
        session=session,
        header_ns=head_ns,
        header_previous_receive=previous_receive,
        footer_ns=footer_ns,
        first_ns=first,
        last_ns=last,
        confirmed_ns=end["confirmed_ns"],
        end_reason=end["reason"],
        subscriptions=subscriptions,
        prints=prints,
    )


def file_identity(path):
    s = path.stat()
    return [s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns]


def index(home, cache, end=None, *, incremental=False):
    # Panel refreshes can reuse a checksum already measured on this unchanged local file.
    # Fixed-cutoff research receipts keep the default full checksum pass.
    memo_path = cache / "file-identities.json"
    memo = {}
    if incremental and memo_path.is_file():
        try:
            stored = json.loads(memo_path.read_bytes())
            if isinstance(stored, dict):
                memo = stored
        except (OSError, ValueError):
            pass
    measured = {}
    scans = []
    for p in sorted((home / "segments").glob("*.jsonl.zst")):
        if end is not None and int(p.name.split(".")[0]) >= end:
            continue
        key = file_identity(p) if incremental else None
        cached = memo.get(p.name)
        if (
            isinstance(cached, list)
            and len(cached) == 2
            and cached[0] == key
            and isinstance(cached[1], str)
            and re.fullmatch(r"[0-9a-f]{64}", cached[1])
        ):
            proof = cached[1]
        else:
            proof = digest(p)
        target = cache / (proof + ".json")
        doc = None
        if target.is_file():
            doc = json.loads(target.read_bytes())
            if doc["file"] != p.name or doc["sha256"] != proof:
                raise ValueError("index mismatch")
        if doc is None or "footer_ns" not in doc:
            doc = extract(home, p, proof)
            atomic(target, raw(doc))
        scans.append(doc)
        if incremental:
            if key != file_identity(p):
                raise ValueError("sealed segment changed during panel refresh")
            measured[p.name] = [key, proof]
    if incremental and measured != memo:
        atomic(memo_path, raw(measured))
    for previous, current in zip(scans, scans[1:]):
        if (
            previous["end_reason"] == "rotate"
            and previous["session"] == current["session"]
            and previous["universe"] == current["universe"]
            and previous["last_ns"] is not None
            and previous["last_ns"] == current["header_previous_receive"]
            and current["first_ns"] == current["header_ns"]
            and previous["footer_ns"] >= current["header_ns"]
        ):
            # The very next message triggers rotation and belongs to the successor.
            previous["confirmed_ns"] = current["first_ns"]
    return scans


def classify(event):
    slug = event["slug"]
    if slug == HEADLINES[event["family"]]:
        return "headline"
    if slug.startswith("top-5-"):
        return "membership_multiple_winners"
    if "released-by" in slug:
        return "overlapping_date_thresholds"
    return (
        "single_binary"
        if event["market_count"] == 1
        else "rank_or_category_check_settlements"
    )


def assemble(catalog, scans):
    markets = {
        m["condition_id"]: m for m in catalog["markets"] if m["family"] in HEADLINES
    }
    observations = defaultdict(list)
    for d in scans:
        for p in d["prints"]:
            m = markets.get(p["cid"])
            if (
                not m
                or m["event_slug"] != HEADLINES[p["family"]]
                or not m["side_binding_valid"]
            ):
                raise ValueError(
                    "headline identity absent or changed in supplied catalog"
                )
            labels = {
                t: label.casefold()
                for t, label in zip(m["tokens"], m["outcomes"], strict=True)
            }
            if labels.get(p["asset"]) != p["outcome"]:
                raise ValueError("headline token identity changed")
            observations[p["cid"]].append(p)
    observed = []
    settlements = {}
    retrospective = []
    for family, slug in HEADLINES.items():
        head = [m for m in markets.values() if m["event_slug"] == slug]
        closed = [
            m
            for m in head
            if m["closed"] is True and m["closed_winner"] in m["outcomes"]
        ]
        winners = [m for m in closed if m["closed_winner"].casefold() == "yes"]
        times = [
            datetime.fromisoformat(m["closed_time"].replace("Z", "+00:00")).timestamp()
            for m in head
            if m.get("closed_time") and m["closed"] is True
        ]
        complete = bool(head) and len(closed) == len(head) and len(times) == len(head)
        C = int(min(times) * 1000) if times else None
        settlements[family] = dict(
            headline_market_count=len(head),
            binary_settled=len(closed),
            yes_winners=[m["condition_id"] for m in winners],
            settlement_and_close_times_complete=complete,
            earliest_confirmed_close_ms=C,
            rule_window_start_ms=C - 48 * 3600 * 1000 if C is not None else None,
        )
        for m in head:
            cid = m["condition_id"]
            trades = observations[cid]
            high = [p for p in trades if Decimal(p["yes_price"]) >= THRESHOLD]
            if high:
                candidate = dict(
                    first_observed=high[0],
                    first_recorded_trade_already_above=trades[0] == high[0],
                    earlier_than_recording_unknown=True,
                    pre_candidate_unobserved_intervals_ns=source_gaps(
                        scans,
                        scans[0]["header_ns"],
                        high[0]["recv_ns"],
                        set(m["tokens"]),
                    ),
                    first_direct_yes=next(
                        (p for p in high if p["outcome"] == "yes"), None
                    ),
                    qualifying_messages=len(high),
                    headline_messages=len(trades),
                    name=m["group_item_title"],
                    gamma_outcome=m["closed_winner"],
                    gamma_observed_ms=m["observed_ms"],
                    selection_used_settlement=False,
                )
                observed.append(candidate)
            if m not in winners or C is None:
                continue
            S_ms = C - 48 * 3600 * 1000
            venue = sorted(
                (p for p in trades if p["venue_ms"] is not None),
                key=lambda p: (p["venue_ms"], p["recv_ns"], p["frame_event"]),
            )
            before = [p for p in venue if p["venue_ms"] < S_ms]
            inside = [p for p in venue if S_ms <= p["venue_ms"] <= C + 3600 * 1000]
            anchor = next(
                (p for p in inside if Decimal(p["yes_price"]) >= THRESHOLD), None
            )
            prior = before[-1] if before else next(iter(inside), None)
            missing = source_gaps(
                scans,
                S_ms * 10**6,
                (anchor["recv_ns"] if anchor else (C + 3600 * 1000) * 10**6),
                set(m["tokens"]),
            )
            retrospective.append(
                dict(
                    family=family,
                    cid=cid,
                    selected_by_gamma_afterwards=True,
                    name=m["group_item_title"],
                    closed_winner=m["closed_winner"],
                    gamma_observed_ms=m["observed_ms"],
                    gamma_complete=complete,
                    headline_winner_count=len(winners),
                    C_ms=C,
                    S_ms=S_ms,
                    first_observed_qualifying_in_protocol_window=anchor,
                    prepriced_test_print=prior,
                    prepriced_on_observed_tape=Decimal(prior["yes_price"]) >= THRESHOLD
                    if prior
                    else None,
                    missing_receive_intervals_ns=missing,
                    comparable_to_single_winner_rule=complete
                    and len(winners) == 1
                    and not missing
                    and anchor is not None
                    and prior is not None
                    and Decimal(prior["yes_price"]) < THRESHOLD
                    and all(p["venue_ms"] is not None for p in trades),
                )
            )
    return observed, settlements, retrospective


def holes(spans, start, stop):
    missing = []
    cur = start
    for lo, hi in sorted(spans):
        lo = max(lo, start)
        hi = min(hi, stop)
        if hi <= cur or hi <= lo:
            continue
        if lo > cur:
            missing.append([cur, lo])
        cur = hi
    if cur < stop:
        missing.append([cur, stop])
    return missing


def source_gaps(scans, start, stop, tokens=frozenset()):
    spans = []
    subs = defaultdict(dict)
    for d in scans:
        subs[d["session"]].update(d["subscriptions"])
        if d["first_ns"] is None or d["confirmed_ns"] is None:
            continue
        if not tokens.issubset(subs[d["session"]]):
            continue
        lo = max([d["first_ns"], *(subs[d["session"]][t] for t in tokens)])
        spans.append((lo, d["confirmed_ns"]))
    return holes(spans, start, stop)
