"""Read-only hourly pool shares on the fixed November 30, 22:45 UTC rewards listing."""

import argparse
import ast
import inspect
from collections import Counter, defaultdict
import csv
from datetime import UTC, datetime
import fcntl
import hashlib
import io
import json
from math import ceil, floor, isfinite
import os
from pathlib import Path
import time

from latency.run import write_json, write_text
from latency.tape_sweep.fetch import exclusion_until
from .capture import ROOT, records
from .formula import levels, maker_score, SCALE
from .protocol_report import multi_rate
from .quoter_selection import _qualified, _score

ANCHOR = 29934645
START = 29934525
MODES = ("by_30s", "observed")
METRICS = ("empty", "best", "half")
VERSION = 1
ROSTER_RECEIPT_SHA = "75f3ce7998357e73b4abf4aaa92b794cd914391ee7b036ba1567054aa13fabde"


def digest_doc(doc):
    return hashlib.sha256(
        json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def method_key(roster_sha):
    # Unrelated portfolio-selection, report or UI changes do not change this series.
    used = (
        config,
        put,
        multi_rate,
        depth,
        levels,
        _qualified,
        maker_score,
        _score,
        quotes,
        score,
        observation,
        config_at,
        record,
        measure,
        merge,
        render,
    )
    return digest_doc(
        [
            VERSION,
            SCALE,
            roster_sha,
            [ast.dump(ast.parse(inspect.getsource(f))) for f in used],
        ]
    )


def read_seal(path, tick, method):
    if not path.exists():
        return None
    cache = json.loads(path.read_bytes())
    checksum = cache.pop("seal_sha256")
    if (
        digest_doc(cache) != checksum
        or cache["tick"] != tick
        or cache["method"] != method
    ):
        raise ValueError("derived minute receipt differs: " + str(tick))
    return cache


def source_compatible(path, stat, saved_stat, saved_sha):
    if stat is None:
        return True  # A verified receipt survives raw retention.
    if saved_stat is None:
        return False  # Newly arrived predecessor can complete a formerly missing quote.
    if saved_stat != stat and sha(path) != saved_sha:
        raise ValueError("immutable raw minute differs: " + path.name)
    return True


def iso(minute):
    return datetime.fromtimestamp(minute * 60, UTC).strftime("%Y-%m-%dT%H:%MZ")


def sha(path):
    with path.open("rb") as inp:
        return hashlib.file_digest(inp, "sha256").hexdigest()


def minute_path(root, tick):
    return root / "minutes" / f"{tick}.jsonl.zst"


def config(row, tick, kind):
    rate = multi_rate(row, tick) if kind == "multi" else float(row["total_daily_rate"])
    result = rate, float(row["rewards_min_size"]), float(row["rewards_max_spread"])
    if not all(isfinite(x) for x in result):
        raise ValueError("nonfinite reward parameters")
    return result


def put(target, cid, value, when):
    if cid not in target:
        target[cid] = (value, when)
    elif target[cid][0] != value:
        target[cid] = (None, when)


def fixed_roster(path):
    source = {"current": {}, "multi": {}}
    identities = {}
    end = None
    with records(path, skip_books=True) as recs:
        for row in recs:
            kind = row["type"]
            if kind in source:
                for m in row["markets"] if kind == "multi" else row["configs"]:
                    cid = m["condition_id"]
                    put(source[kind], cid, config(m, ANCHOR, kind), row["received_ms"])
                    if kind == "multi":
                        identities[cid] = [str(x["token_id"]) for x in m["tokens"]]
            elif kind in ("gamma", "fallback"):
                for m in row["markets"]:
                    if m.get("tokens"):
                        ids = [str(x) for x in m["tokens"]]
                        old = identities.get(m["conditionId"], ids)
                        if set(old) != set(ids):
                            raise ValueError("anchor token routing differs")
                        identities[m["conditionId"]] = ids
            elif kind == "end":
                end = row
    if (
        not end
        or end["minute"] != ANCHOR
        or not all(end.get(k) for k in ("multi_closed", "universe_closed"))
    ):
        raise ValueError("anchor listings are incomplete")
    rows = {}
    for cid in sorted(source["current"].keys() | source["multi"].keys()):
        kind = "multi" if cid in source["multi"] else "current"
        v, _ = source[kind][cid]
        if v is None:
            raise ValueError("conflicting repeated configs in anchor")
        if v[0] >= 20:
            rows[cid] = dict(rate=v[0], source=kind, tokens=identities.get(cid, []))
    if not rows:
        raise ValueError("empty anchor list")
    ids_sha = hashlib.sha256(("\n".join(rows) + "\n").encode()).hexdigest()
    return dict(
        anchor_utc=iso(ANCHOR),
        source_file=path.name,
        source_sha256=sha(path),
        ids_sha256=ids_sha,
        cohort_count=len(rows),
        markets=rows,
        source_receipt={
            k: end.get(k)
            for k in (
                "universe_closed",
                "multi_closed",
                "eligible",
                "both_books",
                "complete",
                "repeated_ids",
                "multi_repeated_ids",
                "errors",
            )
        },
    )


def depth(y, n):
    bids, asks = levels(y, "bids"), levels(y, "asks")
    bb, ba = max(bids), min(asks)
    ts = float(y["tick_size"]) * SCALE
    tick = round(ts)
    if not (
        0 < tick < SCALE
        and abs(ts - tick) < 1e-6
        and float(n["tick_size"]) * SCALE == ts
        and bb < ba
        and bb % tick == 0
        and ba % tick == 0
        and max(levels(n, "bids")) == SCALE - ba
        and min(levels(n, "asks")) == SCALE - bb
    ):
        raise ValueError("mismatched pair/tick")
    return bids, asks, tick


def quotes(book, size, cents):
    b, a, tick = book
    bb, ba = max(b), min(a)
    abb, aba = _qualified(b, a, size)
    v = cents * SCALE / 100
    bh = ah = None
    if abb is not None and aba is not None:
        mid = (abb + aba) / 2
        bh = floor((mid - v / 2) / tick + 1e-9) * tick
        ah = ceil((mid + v / 2) / tick - 1e-9) * tick
        if not (tick <= bh < ba and bb < ah <= SCALE - tick):
            bh = ah = None
    result = {}
    for key, x, y in (("best", bb, ba), ("half", bh, ah)):
        if x is None:
            continue
        mid = (
            max(x, abb if abb is not None else x)
            + min(y, aba if aba is not None else y)
        ) / 2
        result[key] = (x, y, 0 <= mid - x < v and 0 <= y - mid < v)
    return result


def score(book, config_, quote):
    b, a, _ = book
    rate, size, cents = config_
    vals = {}
    abb, aba = _qualified(b, a, size)
    for key, (x, y, in_band) in quote.items():
        v = _score(b, a, abb, aba, size, cents * SCALE / 100, x, y)
        if key == "best" and v["competitor"] is not None:
            vals["empty"] = int(v["competitor"] == 0)
        if in_band and v["share"] is not None:
            vals[key] = v["share"]
    return vals


def observation(path, tick, roster):
    """One pass, keeping only selected markets. Retain packet clocks for the two cutoffs."""
    sources = {"current": {}, "multi": {}}
    books = defaultdict(dict)
    bad = set()
    end = None
    with records(path) as recs:
        for row in recs:
            kind = row["type"]
            if kind in sources:
                for m in row["configs"] if kind == "current" else row["markets"]:
                    cid = m["condition_id"]
                    if cid in roster:
                        put(
                            sources[kind],
                            cid,
                            config(m, tick, kind),
                            row["received_ms"],
                        )
            elif kind == "books":
                at = row["received_ms"]
                for b in row["books"]:
                    cid, tok = b["market"], str(b["asset_id"])
                    if cid not in roster:
                        continue
                    if tok in books[cid] or tok not in roster[cid]["tokens"]:
                        bad.add(cid)
                    books[cid][tok] = (at, b)
            elif kind == "end":
                end = row
    if not end or end["minute"] != tick:
        raise ValueError("missing or wrong seal")
    bad.update(end.get("routing_conflict_cids", []))
    cutoff = (tick + 1) * 60000
    if end.get("finished_ms", cutoff) > cutoff + 60000:
        raise ValueError("invalid minute seal clock")
    out = {}
    for cid in roster:
        cfgs = {k: s[cid] for k, s in sources.items() if cid in s}
        item = dict(cfgs=cfgs)
        out[cid] = item
        pair = books[cid]
        ids = roster[cid]["tokens"]
        if cid in bad or len(ids) != 2 or len(set(ids)) != 2 or set(pair) != set(ids):
            continue
        when = max(pair[t][0] for t in ids)
        if min(pair[t][0] for t in ids) < tick * 60000 or when >= cutoff:
            continue
        try:
            item["book"] = depth(pair[ids[0]][1], pair[ids[1]][1])
            item["when"] = when
        except (KeyError, ValueError, TypeError, OverflowError):
            continue
    return out, end


def config_at(item, cutoff):
    for key in ("multi", "current"):
        if key in item["cfgs"]:
            spec, at = item["cfgs"][key]
            if at <= cutoff:
                return spec, "config_conflict" if spec is None else "known"
    return None, "no_config"


def empty_bins():
    return dict(counts=Counter(), metrics={k: [0, 0.0, 0.0, 0.0, 0] for k in METRICS})


def record(summary, vals, rate, index):
    for key, value in vals.items():
        m = summary["metrics"][key]
        m[0] += 1
        m[1] += value
        m[2] += rate
        m[3] += rate * value
        m[4] |= 1 << index


def measure(roster, data, end, previous, tick):
    bins = {mode: empty_bins() for mode in MODES}
    nxt = {}
    start = tick * 60000
    for index, (cid, anchor) in enumerate(roster.items()):
        item = data[cid]
        for mode, bucket in bins.items():
            cutoff = (
                start + 30000 if mode == "by_30s" else item.get("when", start + 59999)
            )
            conf, why = config_at(item, cutoff)
            if conf is None:
                if why == "no_config" and not item["cfgs"]:
                    why = (
                        "absent_closed_lists"
                        if end.get("universe_closed") and end.get("multi_closed")
                        else "list_unknown"
                    )
                bucket["counts"][why] += 1
                continue
            rate, size, band = conf
            if rate <= 0 or size <= 0 or not 0 < band <= 100:
                bucket["counts"]["no_pool" if rate <= 0 else "invalid_parameters"] += 1
                continue
            bucket["counts"]["rate_changed"] += int(rate != anchor["rate"])
            bucket["counts"]["rate_below_20"] += int(rate < 20)
            if "book" not in item:
                bucket["counts"]["missing_or_invalid_pair"] += 1
                continue
            if item["when"] > cutoff:
                bucket["counts"]["sample_after_cutoff"] += 1
                continue
            book = item["book"]
            if mode == "observed":
                quote = quotes(book, size, band)
                nxt[cid] = ((size, band, book[2]), quote)
            else:
                last = previous.get(cid)
                if not last:
                    bucket["counts"]["no_preceding_quote"] += 1
                    continue
                if last[0] != (size, band, book[2]):
                    bucket["counts"]["parameters_changed"] += 1
                    continue
                quote = last[1]
            vals = score(book, conf, quote)
            record(bucket, vals, rate, index)
            bucket["counts"]["observed"] += 1
    return bins, nxt


def path_stat(path):
    if not path.exists():
        return None
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns]


def merge(target, obs):
    target["counts"].update(obs["counts"])
    for key, m in obs["metrics"].items():
        vals = target["metrics"][key]
        for pos in range(4):
            vals[pos] += m[pos]
        vals[4] |= m[4]


def render(hours, roster_count, first, stop):
    rows = []
    for hour, group in sorted(hours.items()):
        elapsed = min(stop, hour + 60) - max(first, hour)
        state = (
            "full_hour"
            if elapsed == 60
            else "partial_start"
            if hour < first
            else "current_partial"
        )
        for mode in MODES:
            bucket = group[mode]
            row = dict(
                hour_utc=iso(hour),
                mode=mode,
                cohort_markets=roster_count,
                elapsed_minutes=elapsed,
                recorded_minutes=group["recorded"],
                full_listing_minutes=group["listed"],
                complete_book_minutes=group["all_books"],
                window_state=state,
                market_minutes=elapsed * roster_count,
                unrecorded_market_minutes=(elapsed - group["recorded"]) * roster_count,
            )
            for key, m in bucket["metrics"].items():
                n, s, r, sr, bits = m
                row.update(
                    {
                        key + "_n": n,
                        key + "_markets": bits.bit_count(),
                        key + "_share": s / n if n else None,
                        key + "_rate_weighted": sr / r if r else None,
                        key + "_rate_denominator": r,
                    }
                )
            for key in (
                "absent_closed_lists",
                "list_unknown",
                "config_conflict",
                "no_config",
                "no_pool",
                "rate_changed",
                "rate_below_20",
                "invalid_parameters",
                "missing_or_invalid_pair",
                "no_preceding_quote",
                "sample_after_cutoff",
                "parameters_changed",
                "observed",
            ):
                row[key] = bucket["counts"].get(key, 0)
            rows.append(row)
    return rows


def csv_data(rows):
    if not rows:
        return ""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def frozen_csv(doc):
    return csv_data(
        [
            dict(condition_id=cid, anchor_daily_usd=row["rate"], source=row["source"])
            for cid, row in doc["markets"].items()
        ]
    )


def start_update(root=ROOT, stop=None):
    """Produce an atomic offline report up to an exclusive UTC epoch minute; running is idempotent."""
    root = Path(root)
    out = root / "hourly_pool_share"
    out.mkdir(exist_ok=True)
    with (out / "writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"stage": "already_running"}
        return update_locked(root, out, stop)


def update_locked(root, out, stop):
    fr = out / "cohort.json"
    anchor_path = minute_path(root, ANCHOR)
    if fr.exists():
        doc = json.loads(fr.read_bytes())
        if anchor_path.exists() and sha(anchor_path) != doc["source_sha256"]:
            raise ValueError("anchor digest changed")
    else:
        doc = fixed_roster(anchor_path)
        write_json(fr, doc)
    if digest_doc(doc) != ROSTER_RECEIPT_SHA:
        raise ValueError("frozen anchor receipt, identities or rates differ")
    roster = doc["markets"]
    if (
        len(roster) != doc["cohort_count"]
        or hashlib.sha256(("\n".join(sorted(roster)) + "\n").encode()).hexdigest()
        != doc["ids_sha256"]
    ):
        raise ValueError("frozen membership digest changed")
    roster = dict(sorted(roster.items()))
    start = START
    stop = min(
        int(time.time() // 60), stop if stop is not None else int(time.time() // 60)
    )
    if stop <= start:
        raise ValueError("empty observation horizon")
    fingerprint = method_key(doc["source_sha256"])
    caches = out / "minutes" / fingerprint
    caches.mkdir(parents=True, exist_ok=True)
    status = out / "status.json"
    initial = json.loads(status.read_bytes()) if status.exists() else {}
    publish = out
    if initial.get("as_of_utc", "") > iso(stop):
        # Reproducing a historical cutoff must not rewind the live panel. Both
        # publications use the same checked inputs and the same writer lock.
        publish = out / "snapshots" / str(stop)
        publish.mkdir(parents=True, exist_ok=True)
        status = publish / "status.json"
    state = {
        **initial,
        "first_minute_utc": iso(start),
        "cohort_count": len(roster),
        "cohort_sha256": doc["ids_sha256"],
        "requested_stop_utc": iso(stop),
        "stage": "reading_local_files",
    }

    def show(**kwargs):
        state.update(
            kwargs, updated_utc=datetime.now(UTC).isoformat(timespec="seconds")
        )
        write_json(status, state)

    previous_method = initial.get("method_fingerprint")
    if previous_method and previous_method != fingerprint:
        old = out / "minutes" / previous_method
        # A different estimator must never replace historical values with gaps
        # simply because the source was retired. Preserve both old CSV and receipts.
        for path in old.glob("*.json"):
            tick = int(path.stem)
            old_note = json.loads(path.read_bytes())
            required = [tick]
            if old_note["source_stats"][1] is not None:
                required.append(tick - 1)
            if any(not minute_path(root, n).exists() for n in required):
                show(
                    stage="method_change_requires_raw",
                    missing_raw_utc=iso(tick),
                    requested_method=fingerprint,
                )
                return state
    show()
    prev = None
    hours = {}
    for i in range(start, stop):
        if exclusion_until(time.time(), safety=12):
            show(stage="protected_macro_window")
            return state
        hour = i - i % 60
        group = hours.setdefault(
            hour,
            {
                **{m: empty_bins() for m in MODES},
                "recorded": 0,
                "listed": 0,
                "all_books": 0,
            },
        )
        p = minute_path(root, i)
        earlier = minute_path(root, i - 1)
        stat = path_stat(p)
        signature = [stat, path_stat(earlier) if i > start else None]
        cf = caches / (str(i) + ".json")
        cache = read_seal(cf, i, fingerprint)
        if not cache and stat is None:
            prev = {}
            continue
        if (
            cache
            and source_compatible(
                p, stat, cache["source_stats"][0], cache["source_sha256"]
            )
            and (
                stat is None
                or source_compatible(
                    earlier,
                    signature[1],
                    cache["source_stats"][1],
                    cache["predecessor_sha256"],
                )
            )
        ):
            prev = None
        else:
            if prev is None:
                if i > start and earlier.exists():
                    data, end = observation(earlier, i - 1, roster)
                    _, prev = measure(roster, data, end, {}, i - 1)
                    del data
                else:
                    prev = {}
            if i % 5 == 0:
                show(processing_utc=iso(i))
            data, end = observation(p, i, roster)
            metric, prev = measure(roster, data, end, prev, i)
            del data
            cache = dict(
                tick=i,
                method=fingerprint,
                source_stats=signature,
                predecessor_sha256=sha(earlier) if signature[1] else None,
                source_sha256=sha(p),
                bins=metric,
                listing=bool(end.get("universe_closed") and end.get("multi_closed")),
                all_books=bool(end.get("books_complete")),
            )
            write_json(cf, {**cache, "seal_sha256": digest_doc(cache)})
        group["recorded"] += 1
        group["listed"] += cache["listing"]
        group["all_books"] += cache["all_books"]
        for mode in MODES:
            merge(group[mode], cache["bins"][mode])
    rows = render(hours, len(roster), start, stop)
    write_text(publish / "cohort.csv", frozen_csv(doc))
    write_text(publish / "hourly.csv", csv_data(rows))
    complete = [
        r for r in rows if r["mode"] == "by_30s" and r["window_state"] == "full_hour"
    ]
    latest = complete[-1] if complete else None
    show(
        stage="ready",
        as_of_utc=iso(stop),
        hours_complete=len(complete),
        latest_hour_utc=latest["hour_utc"] if latest else None,
        coverage=latest,
        first_partial=rows[0],
        latest_partial=rows[-2]
        if rows[-2]["window_state"] == "current_partial"
        else None,
        utc_clock="end_exclusive",
        method_fingerprint=fingerprint,
    )
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--stop", type=int, help="exclusive UTC epoch minute")
    args = parser.parse_args()
    os.nice(15)
    value = start_update(args.root, args.stop)
    print(
        json.dumps(
            {
                k: value.get(k)
                for k in (
                    "stage",
                    "as_of_utc",
                    "cohort_count",
                    "hours_complete",
                    "latest_hour_utc",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
