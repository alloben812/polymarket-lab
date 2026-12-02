"""Count each public taker print once using keyset pages and disjoint UTC slots."""

import argparse
import fcntl
import json
import os
import time
from collections import Counter
from shutil import disk_usage

import zstandard

from latency.disk_policy import RECORDER_STOP
from latency.tape_sweep import fetch

from . import capture
from .service import bytes_used, load, write_json


def counts(root, start_minute, end_minute):
    """Return per-condition counts and minutes completely bracketed by feed pages."""
    totals = Counter()
    complete = set()
    for tick in range(start_minute, end_minute):
        data = slot_path(root, tick)
        if data.exists():
            with (
                data.open("rb") as f,
                zstandard.ZstdDecompressor().stream_reader(f) as reader,
            ):
                row = json.load(reader)
            if row["minute"] != tick or not row["complete"]:
                raise ValueError("invalid print interval")
            totals.update(row["counts"])
            complete.add(tick)
    return dict(totals), complete


def slot_path(root, tick):
    return root / "trades" / f"{tick}.json.zst"


def seal(root, tick, counts, printable, proof):
    path = slot_path(root, tick)
    if path.exists():
        return
    doc = {
        "minute": tick,
        "complete": True,
        "counts": dict(counts),
        "rewarded_prints": printable,
        **proof,
    }
    packed = zstandard.ZstdCompressor(level=5, write_checksum=True).compress(
        json.dumps(doc, separators=(",", ":")).encode()
    )
    temp = path.with_suffix(".open")
    temp.write_bytes(packed)
    os.replace(temp, path)


def market_tokens(root, tick):
    path = root / "minutes" / f"{tick}.jsonl.zst"
    ids = {}
    if path.exists():
        with capture.records(path, skip_books=True) as rows:
            for row in rows:
                if row["type"] == "multi":
                    ids.update(
                        (t["token_id"], m["condition_id"])
                        for m in row["markets"]
                        for t in m["tokens"]
                    )
                elif row["type"] in ("gamma", "fallback"):
                    ids.update(
                        (t, m["conditionId"])
                        for m in row["markets"]
                        for t in m["tokens"]
                    )
    return ids


def traverse(root, start, end, request, *, paper=False):
    """Walk backward from the global head; each cursor page contains disjoint sequence IDs."""
    tick = end - 1
    if tick < start:
        return
    cursor = None
    used = set()
    high = None
    previous = None
    before_rows = 0

    def routes(minute):
        listed = market_tokens(root, minute)
        if paper:
            from .quoter_trade_tokens import paper_tokens

            extra, unavailable = paper_tokens(root, minute, listed)
            proof = dict(
                paper_pair_markets=len(extra) // 2,
                paper_pair_prints=0,
                unavailable_paper_accounts=unavailable,
            )
            return listed, extra, proof
        return listed, {}, {}

    ids, extra, proof = routes(tick)
    tally = Counter()
    unmatched = 0
    remapped = 0
    samples = []
    pages = 0
    for _ in range(10000):
        page, sent, received = request(cursor)
        pages += 1
        for row in page["data"]:
            ts = row["timestamp"]
            if not isinstance(ts, int) or (previous is not None and previous < ts):
                raise ValueError("out-of-order trade timestamps")
            previous = ts
            if high is None:
                high = ts
                if high < end * 60:
                    # The public global head can be CDN-cached for 300 seconds.
                    end = high // 60
                    tick = end - 1
                    if tick < start:
                        raise ValueError(
                            "public head does not yet bracket the next minute"
                        )
                    ids, extra, proof = routes(tick)
            while ts < tick * 60:
                seal(
                    root,
                    tick,
                    tally,
                    samples,
                    dict(
                        bracket_latest_s=high,
                        bracket_older_s=ts,
                        pages=pages,
                        processed_global_rows=before_rows,
                        unresolved_other_rows=unmatched,
                        token_remapped_rows=remapped,
                        sealed_at_ms=received,
                        **proof,
                    ),
                )
                tick -= 1
                if tick < start:
                    return
                ids, extra, proof = routes(tick)
                tally = Counter()
                unmatched = remapped = 0
                samples = []
            if ts < (tick + 1) * 60:
                raw = row["condition_id"]
                token = row["token_id"]
                cid = ids.get(token, raw.lower() if isinstance(raw, str) else "")
                if capture.ID.fullmatch(cid):
                    tally[cid] += 1
                    # A supplementary pair never repairs an ambiguous public condition ID.
                    # It only retains a directly reported CID/token the paper accounts knew.
                    direct_paper = extra.get(token) == cid
                    if direct_paper:
                        proof["paper_pair_prints"] += 1
                    if token in ids or direct_paper:
                        remapped += int(token in ids and cid != raw)
                        samples.append(
                            [ts, cid, token, row["side"], row["price"], row["size"]]
                        )
                else:
                    # Some non-standard markets expose shortened IDs. Never pad or guess them.
                    unmatched += 1
            before_rows += 1
        cursor = page["pagination"].get("next_cursor")
        if not cursor or cursor in used or not page["data"]:
            raise ValueError("feed ended before the older interval witness")
        used.add(cursor)
    raise ValueError("unexpected global feed depth")


def run(
    through=None,
    root=capture.ROOT,
    *,
    slot_range=None,
    permitted=None,
    status_path=None,
):
    """Default to the immutable C-12 interval; a continuation supplies its own half-open range."""

    out = root / "trades"
    out.mkdir(exist_ok=True, parents=True)
    with (out / "lock").open("a") as guard:
        try:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        plan = load(root / "campaign.json", {})
        if not plan or (out / "refused.json").exists():
            return
        first, stop = (
            slot_range
            if slot_range is not None
            else (plan["start_minute"], plan["end_minute"])
        )
        if slot_range is not None and first < plan["end_minute"]:
            raise ValueError("continuation overlaps C-12")
        status_path = out / "status.json" if status_path is None else status_path
        if permitted is not None and not permitted():
            return
        now = time.time()
        # Leave 75 seconds for publication. Require a newer AND an older print as witnesses.
        end = min(stop, int((now - 75) // 60))
        if through is not None:
            end = min(end, through + 1)
        pending = [i for i in range(first, end) if not slot_path(root, i).exists()]
        if (
            not pending
            or fetch.exclusion_until(now, safety=35)
            or now < load(out / "retry.json", {}).get("until", 0)
        ):
            return
        if bytes_used() >= RECORDER_STOP or disk_usage(root).free < 2_000_000_000:
            write_json(status_path, dict(state="disk_guard", at=now))
            return
        start = min(pending)
        # Only process contiguous missing ranges. Immutable existing minutes can be crossed by the keyset.
        db = fetch.connection()
        client = capture.Client()

        def request(cursor):
            if fetch.exclusion_until(time.time(), safety=35):
                raise capture.Failure("trades", "protected_macro_window")
            fetch.reserve(db, "c12")
            if permitted is not None and not permitted():
                raise capture.Failure("trades", "continuation_paused")
            query = {"taker_only": "true"}
            if cursor:
                query["cursor"] = cursor
            else:
                query["limit"] = 1000
            try:
                return client.request("trades", time.time() + 15, query=query)
            except capture.Failure as exc:
                if exc.reason in ("http_401", "http_403"):
                    write_json(
                        out / "refused.json", dict(reason=exc.reason, at=time.time())
                    )
                    if exc.reason == "http_403":
                        fetch.refusal(db, 403, {})
                if exc.reason == "http_429":
                    delay = max(90, exc.retry)
                    fetch.refusal(db, 429, {"Retry-After": str(delay)})
                    write_json(out / "retry.json", dict(until=time.time() + delay))
                raise

        state = dict(start_minute=start, end_minute_exclusive=end)
        try:
            traverse(root, start, end, request, paper=slot_range is not None)
            state["state"] = (
                "caught_up"
                if all(slot_path(root, t).exists() for t in pending)
                else "awaiting_public_head"
            )
        except (
            capture.Failure,
            fetch.EvidenceError,
            ValueError,
            KeyError,
            TypeError,
        ) as exc:
            state.update(
                state="incomplete",
                reason=exc.reason
                if isinstance(exc, capture.Failure)
                else str(exc)[:140],
            )
        finally:
            db.close()
        write_json(
            status_path,
            {**state, "requests": client.requests, "at": time.time()},
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--through", type=int)
    run(parser.parse_args().through)
