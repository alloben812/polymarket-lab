"""First observed competition thresholds from market creation, using sealed C-12 books."""

import argparse
from contextlib import closing
from datetime import UTC, datetime, timedelta
import fcntl
import io
import json
from pathlib import Path
import re
from statistics import median
import sqlite3
import time
from tempfile import TemporaryDirectory

import zstandard

from latency.run import load_json, write_json
from .capture import ASSET, Client, Failure, ID, ROOT
from .hourly_pool_share import config_at, observation
from .quoter_selection import _qualified, _score
from .formula import SCALE
from .quoter_store import unpack

MINUTE = 60_000
CID_FIELD = re.compile(rb'"condition_id":"(0x[0-9a-f]{64})"')


def market_metadata(row):
    cid = row["conditionId"]
    if not ID.fullmatch(cid):
        raise ValueError("invalid Gamma conditionId")
    stamp = datetime.fromisoformat(row["createdAt"])
    if stamp.tzinfo is None:
        raise ValueError("Gamma createdAt lacks timezone")
    tokens, names = row.get("clobTokenIds"), row.get("outcomes")
    try:
        tokens = json.loads(tokens) if isinstance(tokens, str) else tokens
        names = json.loads(names) if isinstance(names, str) else names
        if not (
            isinstance(tokens, list)
            and isinstance(names, list)
            and len(tokens) == len(names) == 2
            and len(set(tokens)) == 2
            and all(isinstance(t, str) and ASSET.fullmatch(t) for t in tokens)
        ):
            tokens = []
        elif [str(n).lower() for n in names] == ["no", "yes"]:
            tokens = tokens[::-1]
    except (ValueError, TypeError):
        tokens = []
    return dict(
        createdAt=row["createdAt"],
        created_ms=(stamp - datetime(1970, 1, 1, tzinfo=UTC))
        // timedelta(milliseconds=1),
        tokens=tokens,
        slug=row.get("slug"),
    )


def load_created_ms(path=ROOT / "creation" / "markets.json"):
    return {
        cid: m["created_ms"]
        for cid, m in load_json(path, {}).get("markets", {}).items()
    }


def listed_ids(path):
    # The two CLOB listings precede Gamma, fallbacks, and all book packets.
    found = set()
    with path.open("rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as dec:
        with io.BufferedReader(dec) as reader:
            for line in reader:
                if line.startswith((b'{"type":"current",', b'{"type":"multi",')):
                    found.update(v.decode() for v in CID_FIELD.findall(line))
                elif not line.startswith(b'{"type":"start",'):
                    break
    return found


def paper_ids(root):
    ids = set()
    for path in (root / "quoter").rglob("paper.sqlite"):
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            for (packed,) in db.execute(
                "SELECT payload FROM decisions WHERE reason='sealed'"
            ):
                ids.update(unpack(packed).get("roster", []))
    return ids


def publish(path, doc):
    # Multiple offline windows can finish together. Only replace the public
    # path once this writer has closed its own complete file on the same disk.
    with TemporaryDirectory(dir=path.parent) as tmp:
        draft = Path(tmp) / path.name
        write_json(draft, doc)
        draft.replace(path)


def progress(root, phase, **fields):
    home = root / "creation"
    home.mkdir(exist_ok=True)
    publish(
        home / "progress.json",
        {
            "phase": phase,
            "updated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
            **fields,
        },
    )


def collect_dates(root, ids):
    home = root / "creation"
    home.mkdir(exist_ok=True)
    with (home / "writer.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return _collect_dates(root, ids)


def _collect_dates(root, ids):
    home = root / "creation"
    path = home / "markets.json"
    doc = load_json(
        path,
        {"source": "Gamma /markets, condition_ids, market.createdAt", "markets": {}},
    )
    saved = doc["markets"]
    wanted = sorted(ids - saved.keys())
    progress(
        root, "dating", markets_dated=len(ids & saved.keys()), markets_needed=len(ids)
    )
    client = Client()
    client.gap = 2.0
    for offset in range(0, len(wanted), 60):
        batch = wanted[offset : offset + 60]
        if (root / "refused.json").exists() or (root / "quoter" / "STOP").exists():
            raise RuntimeError("public recorder has a refusal or stop marker")
        responses = {}
        for closed in (False, True):
            remaining = sorted(set(batch) - responses.keys())
            if not remaining:
                break
            query = {"condition_ids": remaining, "limit": len(remaining)}
            if closed:
                query["closed"] = "true"
            refusal = load_json(home / "gamma-refusal.json", {})
            if (
                refusal.get("blocked")
                or refusal.get("retry_after_epoch", 0) > time.time()
            ):
                raise RuntimeError(
                    "Gamma creation metadata backfill paused after a refusal"
                )
            try:
                rows, _, at = client.request("gamma", time.time() + 20, query=query)
            except Failure as exc:
                if exc.reason in {"http_401", "http_403", "http_429"}:
                    write_json(
                        home / "gamma-refusal.json",
                        {
                            "reason": exc.reason,
                            "blocked": exc.reason != "http_429",
                            "retry_after_epoch": time.time() + max(60, exc.retry),
                        },
                    )
                raise
            if not isinstance(rows, list):
                raise ValueError("unexpected public metadata response")
            for row in rows:
                cid = row.get("conditionId")
                if cid not in remaining:
                    raise ValueError("Gamma returned an unrequested conditionId")
                try:
                    meta = market_metadata(row)
                except (KeyError, ValueError, TypeError):
                    continue
                item = dict(**meta, retrieved_ms=at)
                if cid in responses and responses[cid] != item:
                    raise ValueError("conflicting Gamma market metadata")
                responses[cid] = item
        saved.update(responses)
        write_json(path, doc)
        progress(
            root,
            "dating",
            markets_dated=len(ids & saved.keys()),
            markets_needed=len(ids),
        )
    return saved


def prepare(root, start, end, *, paper_only=False):
    ids = paper_ids(root)
    collect_dates(root, ids)
    if paper_only:
        return dict(
            quoted_roster_markets=len(ids),
            dates_known=len(
                ids & load_created_ms(root / "creation" / "markets.json").keys()
            ),
        )
    paths = [root / "minutes" / f"{t}.jsonl.zst" for t in range(start, end)]
    listed = set()
    progress(
        root,
        "discovering",
        minutes_needed=end - start,
        markets_dated=len(load_created_ms(root / "creation" / "markets.json")),
    )
    for path in paths:
        if path.exists():
            listed.update(listed_ids(path))
    saved = collect_dates(root, listed)
    universe = dict(
        start=start,
        end_exclusive=end,
        sealed_minutes=sum(p.exists() for p in paths),
        listed_or_configured=len(listed),
        missing_creation_ids=sorted(listed - saved.keys()),
        born={
            cid: saved[cid]
            for cid in sorted(listed & saved.keys())
            if start * MINUTE <= saved[cid]["created_ms"] < end * MINUTE
        },
    )
    publish(root / "creation" / f"cohort-{start}-{end}.json", universe)
    progress(
        root,
        "cohort_ready",
        start=start,
        end_exclusive=end,
        markets_needed=len(listed),
        markets_dated=len(listed & saved.keys()),
        born=len(universe["born"]),
    )
    return {
        **{
            k: v
            for k, v in universe.items()
            if k not in {"born", "missing_creation_ids"}
        },
        "born": len(universe["born"]),
        "missing_creation_ids": len(universe["missing_creation_ids"]),
    }


def project_packet(line, array, key, wanted):
    """Keep target objects from the recorder's compact JSON. Preserve packet clocks."""
    column = b'"' + array + b'":['
    header, sep, tail = line.partition(column)

    def parse_full():
        row = json.loads(line)
        name, field = array.decode(), key.decode()
        row[name] = [m for m in row[name] if m[field].encode() in wanted]
        return (
            json.dumps(row, separators=(",", ":")).encode() + b"\n"
            if row[name]
            else b""
        )

    if not sep or b'"received_ms":' not in header:
        return parse_full()
    content = (
        tail.rsplit(b'],"page_rows":', 1)[0]
        if b'],"page_rows":' in tail
        else tail.removesuffix(b"]}\n")
    )
    if not content:
        return b""
    marker = b'{"' + key + b'":"'
    if not content.startswith(marker) or not content.endswith(b"}"):
        return parse_full()
    # The recorder serializes each accepted object's condition ID first.
    # Configs and price levels nested inside these objects have no such field.
    pieces = content[len(marker) : -1].split(b"}," + marker)
    if len(pieces) != content.count(b'"' + key + b'":'):
        return parse_full()
    kept = [marker + piece + b"}" for piece in pieces if piece[:66] in wanted]
    return header + column + b",".join(kept) + b"]}\n" if kept else b""


def project_minute(path, dest, wanted):
    fields = {
        b"current": (b"configs", b"condition_id"),
        b"multi": (b"markets", b"condition_id"),
        b"books": (b"books", b"market"),
    }
    with (
        path.open("rb") as src,
        zstandard.ZstdDecompressor().stream_reader(src) as dec,
        io.BufferedReader(dec) as lines,
        dest.open("wb") as out,
        zstandard.ZstdCompressor(level=1).stream_writer(out) as enc,
    ):
        for line in lines:
            kind = line.partition(b'",')[0].removeprefix(b'{"type":"')
            if kind in fields:
                filtered = project_packet(line, *fields[kind], wanted)
                if filtered:
                    enc.write(filtered)
            elif kind == b"end":
                enc.write(line)


def list_coverage(root, start, end):
    receipts = {}
    path = root / "coverage.jsonl"
    if path.exists():
        with path.open() as source:
            for line in source:
                if not line.endswith("\n"):
                    continue  # A live recorder may be appending the last receipt.
                row = json.loads(line)
                if start <= row["minute"] < end:
                    receipts[row["minute"]] = row
    return dict(
        expected=end - start,
        receipt_minutes=len(receipts),
        current_complete=sum(bool(m.get("universe_closed")) for m in receipts.values()),
        both_lists_complete=sum(
            bool(m.get("universe_closed") and m.get("multi_closed"))
            for m in receipts.values()
        ),
    )


def competitor(item, when):
    cfg, _ = config_at(item, when)
    if cfg is None or cfg[0] <= 0 or cfg[1] <= 0 or not 0 < cfg[2] <= 100:
        return None
    bids, asks, _ = item["book"]
    size, band = cfg[1:]
    return _score(
        bids, asks, *_qualified(bids, asks, size), size, band * SCALE / 100, None, None
    )["competitor"]


def add_score(market, at, score):
    created = market["created_ms"]
    if at < created or score is None:
        return
    for limit in (10, 100):
        k = str(limit)
        if market["first_at_or_above"][k] is None and score >= limit:
            market["first_at_or_above"][k] = {
                "received_ms": at,
                "elapsed_ms": at - created,
                "elapsed_whole_minutes": (at - created) // MINUTE,
                "score": score,
                "prior_scored_minutes": market["scored_minutes"],
                "prior_last_below_ms": market["last_scored_ms"],
                "missing_earlier_minutes": at // MINUTE
                - created // MINUTE
                - market["scored_minutes"],
            }
    market["scored_minutes"] += 1
    if market["first_scored_ms"] is None:
        market["first_scored_ms"] = at
    market["last_scored_ms"] = at


def threshold_summary(markets, key):
    hits = [
        m["first_at_or_above"][key]
        for m in markets.values()
        if m["first_at_or_above"][key] is not None
    ]
    ages = [v["elapsed_ms"] / MINUTE for v in hits]
    return dict(
        hits=len(hits),
        at_threshold_on_first_score=sum(v["prior_scored_minutes"] == 0 for v in hits),
        hits_with_earlier_missing_minutes=sum(
            v["missing_earlier_minutes"] > 0 for v in hits
        ),
        observed_below_without_hit=sum(
            m["scored_minutes"] > 0 and m["first_at_or_above"][key] is None
            for m in markets.values()
        ),
        never_scored=sum(m["scored_minutes"] == 0 for m in markets.values()),
        earliest_observed_minutes=min(ages, default=None),
        median_observed_minutes_among_hits=median(ages) if ages else None,
        latest_observed_minutes=max(ages, default=None),
    )


def measure(root, start, end):
    cohort = load_json(root / "creation" / f"cohort-{start}-{end}.json")
    if cohort is None or cohort["start"] != start or cohort["end_exclusive"] != end:
        raise ValueError("prepare this exact cohort first")
    result = {
        cid: dict(
            created_ms=m["created_ms"],
            createdAt=m["createdAt"],
            slug=m["slug"],
            first_scored_ms=None,
            last_scored_ms=None,
            scored_minutes=0,
            positive_config_minutes=0,
            first_at_or_above={"10": None, "100": None},
        )
        for cid, m in cohort["born"].items()
    }
    for tick in range(start, end):
        if (tick - start) % 10 == 0:
            progress(
                root,
                "measuring",
                start=start,
                end_exclusive=end,
                minutes_done=tick - start,
                minutes_needed=end - start,
                markets_needed=cohort["listed_or_configured"],
                markets_dated=cohort["listed_or_configured"]
                - len(cohort["missing_creation_ids"]),
            )
        path = root / "minutes" / f"{tick}.jsonl.zst"
        targets = {
            cid: m
            for cid, m in cohort["born"].items()
            if m["created_ms"] < (tick + 1) * MINUTE
        }
        if not targets or not path.exists():
            continue
        with TemporaryDirectory(prefix="reward-book-subset-") as tmp:
            subset = Path(tmp) / "minute.jsonl.zst"
            project_minute(path, subset, {cid.encode() for cid in targets})
            data, _ = observation(subset, tick, targets)
        for cid, item in data.items():
            cfg, _ = config_at(item, (tick + 1) * MINUTE - 1)
            if cfg is None or cfg[0] <= 0:
                continue
            market = result[cid]
            market["positive_config_minutes"] += 1
            if "book" in item:
                add_score(market, item["when"], competitor(item, item["when"]))
    rows = {c: m for c, m in result.items() if m["positive_config_minutes"]}
    for m in rows.values():
        m["unscored_minutes_since_creation"] = (
            end - m["created_ms"] // MINUTE - m["scored_minutes"]
        )
    return dict(
        start=start,
        end_exclusive=end,
        sealed_minutes=cohort["sealed_minutes"],
        listing_minutes=list_coverage(root, start, end),
        listed_or_configured=cohort["listed_or_configured"],
        unknown_creation_count=len(cohort["missing_creation_ids"]),
        born_in_listing=len(result),
        born_lacking_binary_token_route=sum(
            not m["tokens"] for m in cohort["born"].values()
        ),
        born_with_positive_config=len(rows),
        ever_scored=sum(bool(r["scored_minutes"]) for r in rows.values()),
        thresholds={key: threshold_summary(rows, key) for key in ("10", "100")},
        interpretation="First observed at or above, using receipt time of paired books. Earlier crossings between snapshots or during unsampled minutes are possible. Null means no observed crossing before the cutoff. Unknown creation dates were excluded.",
        markets=rows,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("paper-dates", "prepare", "measure"))
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--end-exclusive", type=int)
    a = p.parse_args()
    start = load_json(a.root / "campaign.json")["start_minute"]
    end = a.end_exclusive or min(
        int(time.time() // 60),
        max(int(f.name.split(".")[0]) for f in (a.root / "minutes").glob("*.jsonl.zst"))
        + 1,
    )
    if end <= start:
        p.error("end must follow campaign start")
    if a.action == "measure":
        r = measure(a.root, start, end)
        publish(a.root / "creation" / f"thresholds-{start}-{end}.json", r)
        progress(
            a.root,
            "measured",
            start=start,
            end_exclusive=end,
            minutes_done=end - start,
            minutes_needed=end - start,
            markets_needed=r["listed_or_configured"],
            markets_dated=r["listed_or_configured"] - r["unknown_creation_count"],
            born_scored=r["ever_scored"],
        )
        print(json.dumps({k: v for k, v in r.items() if k != "markets"}))
    else:
        print(
            json.dumps(
                prepare(a.root, start, end, paper_only=a.action == "paper-dates")
            )
        )


if __name__ == "__main__":
    main()
