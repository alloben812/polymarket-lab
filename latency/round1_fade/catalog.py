"""Blind market identities and separately verified Gamma resolutions for RND1-02."""

import argparse
from collections import Counter
import csv
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import fcntl
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import time
from urllib.parse import urlencode
from urllib.robotparser import RobotFileParser

from pmlab.gamma import family, jfield, tag_slugs
from latency.run import write_json
from .source import ROOT, Retry, digest, pinned

GAMMA = "https://gamma-api.polymarket.com"
UA = "research-probe/1.0"
FAM = "soccer-top-ml"
KINDS = {FAM, "soccer-other-ml"}
CID = re.compile(r"0x[0-9a-f]{64}")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")
SHA = re.compile(r"[a-f0-9]{64}")
DATE_START = 1787011200000  # 2026-08-18 UTC
DATE_END = 1795996800000  # 2026-11-30 UTC
LIST_START = 1787616000000  # 2026-08-25 UTC
LIST_END = 1796342400000  # 2026-12-04 UTC
# Same order as LEAGUES before "soccer-top" in the pinned classifier.
BEFORE_TOP = {
    "nfl",
    "cfb",
    "college-football",
    "nba",
    "cbb",
    "ncaa-basketball",
    "wnba",
    "mlb",
    "baseball",
    "nhl",
    "hockey",
}
TOP_TAGS = {
    "epl",
    "premier-league",
    "la-liga",
    "bundesliga",
    "serie-a",
    "ligue-1",
    "ucl",
    "uel",
    "europa-conference-league",
}
FULL_BASE_COUNTS = (24494, 23732, 9247)  # Frozen soccer_follow_books/NOTES_IMPL.md.


TOP_CATALOG_SHA = "c7b31b165c09339c268ceab37c622a5ffa5f8ff1029251e6c264cb7c3424594b"
TOP_COUNTS = (2064, 688, 1692, 564, 372, 124)
FULL_SCOPES = ("full_base", "full_top_oos", "full_top")
SCOPES = ("partial", *FULL_SCOPES)


def timestamp(v, *, utc_column=False):
    if type(v) is int:
        if not 0 < v < 10**14:
            raise ValueError("invalid kickoff milliseconds")
        return v
    dt = (
        v
        if isinstance(v, datetime)
        else datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    )
    if not dt.tzinfo:
        if not utc_column:
            raise ValueError("timestamp lacks UTC offset")
        dt = dt.replace(tzinfo=UTC)
    return int(dt.timestamp() * 1000)


def bool_field(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.lower() in ("true", "false"):
        return v.lower() == "true"
    raise ValueError("unrecognized sample flag")


def tokens(v):
    ids = jfield(v)
    if (
        not isinstance(ids, (tuple, list))
        or len(ids) != 2
        or any(
            not isinstance(x, str) or not x.isdigit() or not 0 < int(x) < 2**256
            for x in ids
        )
        or ids[0] == ids[1]
    ):
        raise ValueError("invalid token identity or order")
    return list(ids)


@lru_cache(maxsize=1)
def sample():
    data = pinned("studies/gaps/exchange_sweep_tapes/sample_full.json.gz")
    selected = [r for r in json.loads(gzip.decompress(data)) if r["fam"] in KINDS]
    return {r["cid"] for r in selected}, {r["event"] for r in selected}, digest(data)


def normalize(row):
    cid = str(row.get("cid") or row.get("condition_id") or "").lower()
    event = row.get("event") or row.get("match_id")
    slug = row.get("slug")
    fam = row.get("fam") or row.get("family")
    if (
        not CID.fullmatch(cid)
        or not all(isinstance(x, str) and SLUG.fullmatch(x) for x in (event, slug))
        or fam not in KINDS
    ):
        raise ValueError("invalid frozen identity")
    start = row.get("start_ms") or row.get("start_utc") or row.get("start")
    if isinstance(start, str) and start.isdigit():
        start = int(start)
    ids = row.get("tokens") or [row.get("token0"), row.get("token1")]
    rate = number_rate(row.get("fee_rate"))
    return dict(
        cid=cid,
        match_id=event,
        slug=slug,
        fam=fam,
        start_ms=timestamp(start, utc_column=True),
        tokens=tokens(ids),
        rate=rate if rate is not None else 0.05,
    )


def number_rate(v):
    if v in ("", None):
        return None
    r = float(v)
    if not 0 <= r <= 1:
        raise ValueError("invalid fee schedule")
    return r


def read_rows(path):
    if path.suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            yield from csv.DictReader(f)
    elif path.suffix == ".parquet":
        import pyarrow.parquet as pq

        table = pq.ParquetFile(path)
        # Do not ingest results, P&L or trade columns from an unredacted source.
        fields = set(
            "cid condition_id event match_id slug fam family start_ms start_utc start tokens token0 token1 fee_rate in_sample in_sample_market oos start_mkt".split()
        )
        for batch in table.iter_batches(
            columns=[n for n in table.schema_arrow.names if n in fields], batch_size=512
        ):
            yield from batch.to_pylist()
    else:
        raise ValueError("catalog must be CSV or Parquet")


def blind_markets(path, scope, *, include_in_sample=False):
    in_ids, in_events, _ = sample()
    counts = Counter()
    rows = {}
    token_cids = {}
    starts = {}
    in_events = set(in_events)
    flags = {}
    official_oos = {}
    market_starts = {}
    for original in read_rows(path):
        if (
            scope != "partial"
            and not (original.get("start_ms") or original.get("start_utc"))
            and re.fullmatch(
                r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}", str(original.get("start"))
            )
        ):
            raise ValueError(
                "original CSV rounded kickoff to minutes; supply exact UTC kickoff for a full roster"
            )
        r = normalize(original)
        cid = r["cid"]
        if cid in rows:
            raise ValueError("duplicate catalog condition")
        for t in r["tokens"]:
            if t in token_cids:
                raise ValueError("token belongs to multiple markets")
            token_cids[t] = cid
        raw_flag = original.get("in_sample")
        if raw_flag is not None and raw_flag != "":
            flags[cid] = bool_field(raw_flag)
        key = r["match_id"]
        if scope == "full_top":
            if bool_field(original.get("in_sample_market")) != (cid in in_ids):
                raise ValueError("market sample flag disagrees with pinned tape sample")
            if raw_flag in (None, "") or r["fam"] != FAM:
                raise ValueError("missing sample flag or wrong family")
            official_oos[cid] = bool_field(original.get("oos"))
            kickoff = timestamp(original["start_mkt"])
            market_starts[key] = min(market_starts.get(key, kickoff), kickoff)
        if cid in in_ids:
            in_events.add(key)
        if key in starts and r["start_ms"] != starts[key]:
            raise ValueError(
                "inconsistent match kickoff; supply normalized event start"
            )
        starts[key] = r["start_ms"]
        rows[cid] = r
    out = {}
    reference = {}
    oos_events = set()
    for cid, r in rows.items():
        ins = r["match_id"] in in_events
        if cid in flags and flags[cid] != ins:
            raise ValueError("frozen event-wide sample disagrees with official flag")
        r["in_sample"] = ins
        in_window = DATE_START <= r["start_ms"] < DATE_END
        if cid in official_oos and official_oos[cid] != (not ins and in_window):
            raise ValueError("OOS flag disagrees with independent eligibility")
        if ins and in_window and r["fam"] == FAM:
            reference[cid] = r
        if not ins and in_window:
            counts["oos"] += 1
            oos_events.add(r["match_id"])
            if r["fam"] == FAM:
                out[cid] = r
    if (
        scope == "full_base"
        and (len(rows), counts["oos"], len(oos_events)) != FULL_BASE_COUNTS
    ):
        raise ValueError("published full-base market and event counts differ")
    if scope == "full_top_oos" and (not out or len(out) != len(rows)):
        raise ValueError("top OOS receipt contains other markets")
    if scope == "full_top":
        top_counts = (
            len(rows),
            len(starts),
            len(out),
            len(oos_events),
            len(reference),
            len({r["match_id"] for r in reference.values()}),
        )
        if (
            top_counts != TOP_COUNTS
            or market_starts != starts
            or file_sha(path) != TOP_CATALOG_SHA
        ):
            raise ValueError("canonical top catalog counts, match starts or SHA differ")
    if include_in_sample:
        out.update(reference)
    return out, len(rows)


def file_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def attest(spec):
    ref = spec.get("journal_ref", "")
    filename = spec.get("journal_file", "")
    if not re.fullmatch(r"[a-f0-9]{40}", ref) or not re.fullmatch(
        r"\d{8}-\d{4}Z-claude-codex-[a-z0-9-]+\.md", filename
    ):
        raise ValueError("full scope needs the coordinator journal source")
    cwd = Path(__file__).parent
    if subprocess.run(
        ["git", "merge-base", "--is-ancestor", ref, "origin/journal"], cwd=cwd
    ).returncode:
        raise ValueError("receipt is not in the coordinator journal")
    msg = subprocess.check_output(
        ["git", "show", f"{ref}:journal/{filename}"], cwd=cwd, text=True
    )
    n = spec.get("rows_expected")
    if spec["sha256"] not in msg or (
        spec["scope"] in ("full_top_oos", "full_top")
        and (
            type(n) is not int
            or n < 1
            or not re.search(
                rf"(?<!\d){n}(?!\d)", re.sub(r"(?<=\d)[,\s]+(?=\d)", "", msg)
            )
        )
    ):
        raise ValueError(
            "coordinator receipt does not attest the input digest and count"
        )


def install(
    root, path, sha256, *, scope="partial", journal_file=None, expected_rows=None
):
    """Register a full roster only after reading the coordinator's explicit scope and checksum."""
    root, path = Path(root), Path(path)
    if (
        scope not in SCOPES
        or not SHA.fullmatch(sha256)
        or path.stat().st_size > 250_000_000
    ):
        raise ValueError("invalid catalog descriptor")
    if file_sha(path) != sha256:
        raise ValueError("blind catalog SHA-256 mismatch")
    receipt = dict(scope=scope, sha256=sha256, rows_expected=expected_rows)
    if scope != "partial":
        receipt.update(
            journal_file=journal_file or "",
            journal_ref=subprocess.check_output(
                ["git", "rev-parse", "origin/journal"],
                cwd=Path(__file__).parent,
                text=True,
            ).strip(),
        )
        attest(receipt)
    _, n = blind_markets(path, scope)
    if expected_rows is not None and n != expected_rows:
        raise ValueError("blind market row count mismatch")
    target = Path(root) / "catalog"
    target.mkdir(parents=True, exist_ok=True)
    dest = target / (sha256 + path.suffix)
    with (target / "install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not dest.exists():
            tmp = dest.with_suffix(".tmp")
            shutil.copyfile(path, tmp)
            if file_sha(tmp) != sha256:
                raise ValueError("input changed while importing")
            tmp.replace(dest)
        write_json(
            target / "input.json", {**receipt, "input_name": dest.name, "rows": n}
        )
    return receipt


def revision(root):
    """Cheap watcher signal; load() verifies the immutable source before counting an hour."""
    path = Path(root) / "catalog" / "input.json"
    if not path.exists():
        return None
    v = json.loads(path.read_bytes())
    return (
        v.get("sha256")
        if v.get("scope") in FULL_SCOPES
        and v.get("journal_ref")
        and SHA.fullmatch(str(v.get("sha256")))
        else None
    )


def read_manifest(folder, *, include_in_sample=False):
    receipt = folder / "input.json"
    if not receipt.exists():
        return {}, dict(
            catalog_complete=False,
            catalog_sha256=None,
            source="local_gamma_print_ids",
            reason="missing_blind_catalog",
        )
    spec = json.loads(receipt.read_bytes())
    sha = spec["sha256"]
    name = spec["input_name"]
    if (
        not SHA.fullmatch(sha)
        or name not in (sha + ".csv", sha + ".parquet")
        or file_sha(folder / name) != sha
    ):
        raise ValueError("stored blind catalog integrity failure")
    if spec["scope"] not in SCOPES:
        raise ValueError("unknown catalog scope")
    if spec["scope"] != "partial":
        attest(spec)
    rows, n = blind_markets(
        folder / name, spec["scope"], include_in_sample=include_in_sample
    )
    if (
        n != spec["rows"]
        or spec.get("rows_expected") is not None
        and n != spec["rows_expected"]
    ):
        raise ValueError("stored blind catalog count mismatch")
    return rows, dict(
        catalog_complete=spec["scope"] in FULL_SCOPES and bool(spec.get("journal_ref")),
        catalog_sha256=sha,
        source="frozen_" + spec["scope"],
        manifest_rows=n,
        in_sample_coverage=spec["scope"] in ("full_base", "full_top"),
        journal_file=spec.get("journal_file"),
    )


def compact(raw):
    cid = str(raw.get("conditionId") or "").lower()
    if not CID.fullmatch(cid):
        raise ValueError("invalid Gamma CID")
    evs = {e.get("slug") for e in raw.get("events", []) if e.get("slug")}
    # Limit storage to public security identifiers, terms, clocks and closed resolution.
    selected = {
        k: raw.get(k)
        for k in (
            "slug",
            "closed",
            "outcomePrices",
            "clobTokenIds",
            "endDate",
            "gameStartTime",
            "eventStartTime",
            "volumeNum",
            "sportsMarketType",
            "secondsDelay",
        )
    }
    selected.update(
        cid=cid,
        event=next(iter(evs)) if len(evs) == 1 else None,
        category=family(raw),
        tags=tag_slugs(raw),
        fee_rate=(raw.get("feeSchedule") or {}).get("rate"),
    )
    return selected


def gamma_base(r):
    if not r or r.get("closed") is not True:
        return None, "not_confirmed_closed"
    tags = set(str(t).lower() for t in r.get("tags", []))
    if not tags:
        return None, "missing_tags"
    if (
        r["category"] not in ("sports", "other")
        or "esports" in tags
        or tags & BEFORE_TOP
        or not tags & TOP_TAGS
        or r["category"] != "sports"
        and "sports" not in tags
        or str(r.get("sportsMarketType", "")).lower()
        not in ("moneyline", "child_moneyline", "tennis_completed_match")
    ):
        return None, "other_family"
    try:
        end = timestamp(r["endDate"])
        volume = float(r["volumeNum"])
        if not LIST_START <= end < LIST_END or not volume >= 500:
            return None, "outside_listing"
        row = normalize(
            dict(
                cid=r["cid"],
                event=r["event"],
                slug=r["slug"],
                fam=FAM,
                start_ms=timestamp(r.get("gameStartTime") or r.get("eventStartTime")),
                tokens=tokens(r["clobTokenIds"]),
                fee_rate=r["fee_rate"],
            )
        )
    except (TypeError, ValueError, KeyError, OverflowError):
        return None, "missing_market_identity"
    ids, evs, _ = sample()
    if row["cid"] in ids or row["match_id"] in evs:
        return None, "in_sample_match"
    if not DATE_START <= row["start_ms"] < DATE_END:
        return None, "outside_kickoff_window"
    row["in_sample"] = False
    return row, "partial_market"


def resolved(r, row):
    if not r:
        return None, "gamma_missing"
    try:
        ids = tokens(r["clobTokenIds"])
        if (
            r["cid"] != row["cid"]
            or r["slug"] != row["slug"]
            or set(ids) != set(row["tokens"])
            or r.get("event") != row["match_id"]
        ):
            return None, "gamma_identity_mismatch"
        if r["closed"] is not True:
            return None, "not_confirmed_closed"
        prices = jfield(r["outcomePrices"])
        if not isinstance(prices, list) or len(prices) != 2:
            return None, "invalid_resolution_fields"
        px = [Decimal(str(v)) for v in prices]
        if not all(v.is_finite() and 0 <= v <= 1 for v in px):
            return None, "invalid_resolution_fields"
        if sorted(px) != [0, 1]:
            return None, "no_binary_result"
        return row["tokens"].index(ids[px.index(1)]), "verified_closed_binary"
    except (KeyError, ValueError, InvalidOperation, TypeError):
        return None, "invalid_resolution_fields"


def robots(folder, wire):
    now = time.time()
    cache = folder / "robots.json"
    if cache.exists() and now - cache.stat().st_mtime < 86400:
        txt = json.loads(cache.read_bytes())["rules"]
    else:
        try:
            txt = wire.get(GAMMA + "/robots.txt", 128_000).decode()
        except Retry as exc:
            if str(exc) != "HTTP 404":
                raise
            txt = ""
        write_json(cache, dict(rules=txt))
    parser = RobotFileParser()
    parser.parse(txt.splitlines())
    if txt and not parser.can_fetch(UA, GAMMA + "/markets"):
        raise PermissionError("Gamma robots excludes markets")


def inventory(folder, wire, requested, update):
    if not requested:
        return {}
    result = {}
    pending = []
    now = time.time()
    db = sqlite3.connect(folder / "gamma.sqlite")
    try:
        db.execute(
            "CREATE TABLE IF NOT EXISTS markets(cid TEXT PRIMARY KEY, checked REAL NOT NULL, payload TEXT)"
        )
        for cid in sorted(requested):
            cached = db.execute(
                "SELECT checked,payload FROM markets WHERE cid=?", (cid,)
            ).fetchone()
            if cached and now - cached[0] < 86400:
                result[cid] = json.loads(cached[1]) if cached[1] else None
            else:
                pending.append(cid)
        if pending:
            robots(folder, wire)
        for off in range(0, len(pending), 20):
            batch = pending[off : off + 20]
            q = urlencode(
                [("condition_ids", cid) for cid in batch]
                + [("closed", "true"), ("include_tag", "true"), ("limit", "100")]
            )
            data = json.loads(wire.get(GAMMA + "/markets?" + q, 8_000_000))
            if not isinstance(data, list) or len(data) > len(batch):
                raise ValueError("unbounded Gamma response")
            page = {}
            for row in data:
                r = compact(row)
                if r["cid"] not in batch or r["cid"] in page:
                    raise ValueError("unexpected or duplicate Gamma CID")
                page[r["cid"]] = r
            with db:
                for cid in batch:
                    result[cid] = page.get(cid)
                    db.execute(
                        "INSERT OR REPLACE INTO markets VALUES(?,?,?)",
                        (
                            cid,
                            time.time(),
                            json.dumps(result[cid]) if result[cid] else None,
                        ),
                    )
            update(
                stage="gamma_catalog",
                catalog_ids_checked=len(result),
                catalog_ids_requested=len(requested),
            )
    finally:
        db.close()
    return result


def load(root, wire, update, *, condition_ids=None, include_in_sample=False):
    folder = Path(root) / "catalog"
    folder.mkdir(parents=True, exist_ok=True)
    markets, proof = read_manifest(folder, include_in_sample=include_in_sample)
    ids = set() if condition_ids is None else {str(s).lower() for s in condition_ids}
    if not all(CID.fullmatch(s) for s in ids):
        raise ValueError("invalid requested archive CID")
    known = proof["catalog_complete"]
    targets = ids & markets.keys() if known else ids
    data = inventory(folder, wire, targets, update)
    diagnostics = Counter()
    unknown_ids = set()
    if not known:
        for cid, raw in data.items():
            if cid in markets:
                continue
            r, reason = gamma_base(raw)
            diagnostics[reason] += 1
            if reason in (
                "not_confirmed_closed",
                "missing_tags",
                "missing_market_identity",
            ):
                unknown_ids.add(cid)
            if r:
                markets[r["cid"]] = r
        # Only the supplied markets are known. Use their earliest kickoff, flagging
        # this partial match universe explicitly until the frozen roster arrives.
        starts = {}
        for r in markets.values():
            ev = r["match_id"]
            starts[ev] = min(starts.get(ev, r["start_ms"]), r["start_ms"])
        for r in markets.values():
            r["start_ms"] = starts[r["match_id"]]
    reasons = Counter()
    for cid, r in markets.items():
        raw = data.get(cid)
        winner, status = resolved(raw, r) if cid in targets else (None, "not_requested")
        r["winner"], r["winner_status"] = winner, status
        r["outcome_status"] = (
            "binary"
            if status == "verified_closed_binary"
            else "nonbinary"
            if status == "no_binary_result"
            else "missing"
        )
        if cid in targets and r["outcome_status"] == "missing":
            unknown_ids.add(cid)
        if raw and status not in (
            "gamma_identity_mismatch",
            "invalid_resolution_fields",
        ):
            rate = number_rate(raw.get("fee_rate"))
            if rate is not None:
                r["rate"] = rate
        reasons[status] += 1
    proof.update(
        roster_complete=known,
        catalog_complete=known and not unknown_ids,
        unknown_identity_or_outcome_ids=sorted(unknown_ids),
        unknown_by_sample={
            group: sorted(
                cid
                for cid in unknown_ids
                if cid in markets and markets[cid]["in_sample"] == flag
            )
            for group, flag in (("oos", False), ("in_sample", True))
        },
        unclassified_unknown_ids=sorted(unknown_ids - markets.keys()),
        sample_sha256=sample()[2],
        requested_cids_sha256=digest("\n".join(sorted(ids)).encode()),
        gamma_inputs_sha256=digest(
            json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
        ),
        requested_ids=len(ids),
        queried_ids=len(targets),
        top_oos_markets=sum(not r["in_sample"] for r in markets.values()),
        included_in_sample_markets=sum(r["in_sample"] for r in markets.values()),
        qualification_counts=dict(diagnostics),
        resolution_counts=dict(reasons),
    )
    if not known:
        proof["catalog_sha256"] = digest(
            json.dumps(
                sorted(
                    (cid, r["match_id"], r["start_ms"], r["tokens"])
                    for cid, r in markets.items()
                ),
                separators=(",", ":"),
            ).encode()
        )
    return markets, proof


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--sha256", required=True)
    cli.add_argument("--scope", choices=SCOPES, default="partial")
    cli.add_argument("--journal-file")
    cli.add_argument("--expected-rows", type=int)
    args = cli.parse_args()
    print(
        json.dumps(
            install(
                ROOT,
                args.file,
                args.sha256,
                scope=args.scope,
                journal_file=args.journal_file,
                expected_rows=args.expected_rows,
            )
        )
    )
