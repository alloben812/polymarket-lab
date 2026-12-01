"""Offline audit of the sealed daily cohort against the coordinator's published rows."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess

from pmlab.fees import taker_fee

DAY = "2026-08-18"
HOUR = 3_600_000
REPO = Path(__file__).resolve().parents[2]
ROOT = REPO / "latency/data/lead3-archive/semantic-2051"
REF = "e9553d4242b89fdc0ac2132bebcb557e502eddd6"
JOURNAL = "journal/20261130-2037Z-claude-codex-parallel-streams-56-result.md"


def digest(data):
    return sha256(data).hexdigest()


def json_digest(doc):
    return digest(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode())


def millis(utc):
    return round(datetime.fromisoformat(utc.replace("Z", "+00:00")).timestamp() * 1000)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def require(ok, message):
    if not ok:
        raise ValueError(message)


def catalog(root, day=DAY):
    bounds = json.loads((root / "bounds.json").read_bytes())
    markets, excluded, hours = {}, {}, {}
    uri = (root / "catalog-v2.sqlite").resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        for (text,) in conn.execute("SELECT body FROM markets"):
            m = json.loads(text)
            end, close = m["end_ms"], m["close_ms"]
            if iso(end)[:10] != day:
                continue
            start = end - HOUR
            if start < bounds["start_ms"]:
                excluded[m["slug"]] = "before_first_published_hour"
            elif close is None or close > bounds["end_ms"]:
                excluded[m["slug"]] = "window_not_contained"
            elif close <= start:
                excluded[m["slug"]] = "closed_before_window"
            else:
                cid = m["condition_id"]
                require(cid not in markets, "duplicate catalog condition")
                markets[cid] = m
                for h in range(
                    max(start // HOUR - 1, bounds["start_ms"] // HOUR),
                    (close - 1) // HOUR + 1,
                ):
                    hours.setdefault(iso(h * HOUR)[:13], set()).add(
                        cid.removeprefix("0x")
                    )
    finally:
        conn.close()
    return markets, excluded, hours


def verify_hours(root, expected, receipt):
    result = []
    observed = Counter()
    manifests = {m["hour"]: m for m in receipt["archive"]}
    require(
        set(expected) == set(manifests), "planned hours differ from decision receipt"
    )
    for label, ids in sorted(expected.items()):
        base = root / "hours" / receipt["day"]
        note = json.loads((base / (label + ".json")).read_bytes())
        own = note.pop("receipt_sha256")
        require(json_digest(note) == own, "hour receipt hash mismatch")
        require(
            note["hour"] == label
            and note["day"] == receipt["day"]
            and note["archive"] == manifests[label],
            "hour not bound to the decision receipt",
        )
        require(set(note["pairs"]) <= ids, "foreign canonical ID")
        scoped = [receipt["scope_sha256"], label, sorted("0x" + i for i in ids)]
        require(
            note["identity"] == json_digest(scoped),
            "hour belongs to a different catalog scope",
        )
        tape = base / note["file"]
        require(digest(tape.read_bytes()) == note["sha256"], "hour tape hash mismatch")
        hour_rows = Counter()
        # The hour format stores the condition ID first. Decoding just that value
        # avoids materializing over a million full depths and price updates.
        with gzip.open(tape, "rb") as rows:
            for line in rows:
                field, delimiter, _ = line.partition(b",")
                require(
                    delimiter and field.startswith(b'["') and field.endswith(b'"'),
                    "invalid hourly condition prefix",
                )
                hour_rows[json.loads(field[1:])] += 1
        require(
            set(hour_rows) <= ids and sum(hour_rows.values()) == note["event_rows"],
            "archive row count or membership differs",
        )
        observed.update(hour_rows)
        result.append(
            dict(
                hour=label,
                planned_markets=len(ids),
                pairs=len(note["pairs"]),
                rows=note["event_rows"],
                tape_sha256=note["sha256"],
                receipt_sha256=own,
            )
        )
    return result, observed


def reference(journal_repo, day=DAY):
    raw = subprocess.check_output(
        ["git", "-C", str(journal_repo), "show", f"{REF}:{JOURNAL}"]
    )
    rows = {}
    for line in raw.decode().splitlines():
        if not line.startswith(f"| {day[5:]} "):
            continue
        at, slug, status, ask, won, side = [
            s.strip() for s in line.strip("|").split("|")
        ]
        utc = f"2026-{at.replace(' ', 'T')}Z"
        key = (millis(utc), slug)
        require(key not in rows, "duplicate reference key")
        rows[key] = dict(
            status=status.split(" ", 1)[0],
            ask=ask,
            won={"да": True, "нет": False, "-": None}[won],
            view={"своя": "native", "зеркало": "complement"}[side],
        )
        if "двух missed" in status:
            rows[key]["prior_attempts"] = ["missed", "missed"]
        elif "после below_min" in status:
            rows[key]["prior_attempts"] = ["below_min"]
    require(
        len(rows) == {DAY: 5, "2026-08-19": 15}[day], "unexpected published date table"
    )
    return rows, digest(raw)


def verify_fill(row, min_size):
    levels = [(Decimal(p), Decimal(q)) for p, q in row.get("fill_levels", [])]
    if row["status"] != "filled":
        require(
            not levels
            and Decimal(row.get("fee_usd", "0"))
            == Decimal(row["cost_usd"])
            == Decimal(row["shares"])
            == 0,
            "cost in unfilled row",
        )
        return
    require(bool(levels), "missing fill levels")
    volume = sum(q for _, q in levels)
    principal = sum(p * q for p, q in levels)
    require(
        principal <= Decimal("10") + Decimal("1e-20"), "fill exceeds principal budget"
    )
    fee = sum(Decimal(str(taker_fee(float(q), float(p), 0.01))) for p, q in levels)
    require(
        all(0 < p <= Decimal(row["limit"]) and q > 0 for p, q in levels),
        "fill above limit or invalid size",
    )
    require(
        volume == Decimal(row["shares"]) and volume >= Decimal(str(min_size)),
        "invalid fill volume",
    )
    require(
        abs(principal - Decimal(row["cost_usd"]) + fee) < Decimal("1e-20")
        and fee == Decimal(row["fee_usd"]),
        "inconsistent fixed-rate fee or cost",
    )


def audit(root, journal_repo, day=DAY):
    receipt_file = root / "days" / (day + ".json")
    receipt = json.loads(receipt_file.read_bytes())
    require(receipt["day"] == day, "wrong decision date")
    tape = receipt_file.parent / receipt["file"]
    require(
        digest(tape.read_bytes()) == receipt["sha256"],
        "decision ledger checksum mismatch",
    )
    market_map, excluded, planned = catalog(root, day)
    require(
        excluded == {o["slug"]: o["reason"] for o in receipt["excluded"]},
        "exclusion set differs",
    )
    hours, observed = verify_hours(root, planned, receipt)

    decisions, ids = {}, set()
    polls, bbo = Counter(), Counter()
    hidden = observations = 0
    missing_canonical, gaps, classes = [], {}, Counter()
    with gzip.open(tape, "rt") as src:
        for line in src:
            item = json.loads(line)
            m, grid = item["market"], item["grids"][0]
            cid = m["condition_id"]
            require(
                Decimal(m["fixed_rate"]) == Decimal("0.01"), "unexpected protocol rate"
            )
            require(
                cid not in ids and all(m[k] == v for k, v in market_map[cid].items()),
                "decision catalog identity mismatch",
            )
            ids.add(cid)
            classes[m["semantic_class"]] += 1
            if not item["canonical"]:
                missing_canonical.append(m["slug"])
            if item["missing_hours"]:
                gaps[cid] = item["missing_hours"]
            require(
                item["rows_read"] == observed[cid.removeprefix("0x")],
                "market row count differs",
            )
            observations += item["rows_read"]
            measured = Counter()
            states = Counter()
            for r in grid["rows"]:
                if isinstance(r, list):
                    _, state, run = r
                    require(run > 0, "invalid run")
                    states[state] += run
                    continue
                states[r["status"]] += 1
                if "bbo_match" not in r:
                    continue
                side = m["tokens"].index(r["token"])
                won = (
                    m["winner"] == m["outcomes"][side]
                    if m["winner"] is not None
                    else None
                )
                require(
                    won is r["won"], "stored resolution inconsistent with market winner"
                )
                label = {True: "matched", False: "mismatch", None: "missing"}[
                    r["bbo_match"]
                ]
                measured[label] += 1
                filled = r["status"] == "filled"
                pnl = None
                verify_fill(r, m["min_size"])
                if filled and won is not None:
                    pnl = (Decimal(r["shares"]) if won else Decimal(0)) - Decimal(
                        r["cost_usd"]
                    )
                key = r["t_d"], m["slug"]
                require(key not in decisions, "duplicate decision key")
                decisions[key] = dict(
                    utc=iso(key[0]),
                    slug=m["slug"],
                    cid=cid,
                    status=r["status"],
                    ask=r["ask_at_trigger"],
                    outcome=m["outcomes"][side],
                    view="native" if r["token"] == item["canonical"] else "complement",
                    won=won if filled else None,
                    shares=r["shares"],
                    cost_usd=r["cost_usd"],
                    fee_usd=r.get("fee_usd"),
                    net_pnl_usd=str(pnl) if pnl is not None else None,
                    bbo_match=r["bbo_match"],
                )
            require(
                states == Counter(grid["counts"]), "decision runs disagree with counts"
            )
            require(
                not (measured - Counter(grid["bbo"])),
                "BBO evidence exceeds market counters",
            )
            hidden += sum((Counter(grid["bbo"]) - measured).values())
            bbo.update(grid["bbo"])
            polls.update(states)
    require(
        len(ids) == receipt["markets"] and ids == set(market_map),
        "incomplete or foreign market cohort",
    )
    require(
        observations == receipt["observations"] == sum(h["rows"] for h in hours),
        "hourly row count mismatch",
    )
    require(
        classes == Counter(receipt["classes"])
        and sorted(missing_canonical) == sorted(receipt["missing_canonical"])
        and gaps == {k: v for k, v in receipt["missing_hours"].items() if v},
        "coverage counters differ",
    )

    peer, peer_sha = reference(journal_repo, day)
    rows = []
    for key, expected in sorted(peer.items()):
        actual = decisions.get(key)
        flags = {}
        if actual:
            flags = {
                k: actual[k] == v
                for k, v in expected.items()
                if v is not None and k not in ("ask", "prior_attempts")
            }
            flags["ask"] = Decimal(str(actual["ask"])) == Decimal(expected["ask"])
            if "prior_attempts" in expected:
                prior = [
                    r["status"]
                    for (t, slug), r in sorted(decisions.items())
                    if t < key[0] and slug == key[1]
                ]
                flags["prior_attempts"] = prior == expected["prior_attempts"]
        rows.append(
            dict(
                utc=iso(key[0]),
                slug=key[1],
                published=expected,
                local=actual,
                checks=flags,
                matched=bool(actual and all(flags.values())),
            )
        )
    filled = [d for d in decisions.values() if d["status"] == "filled"]
    resolved = [
        Decimal(d["net_pnl_usd"]) for d in filled if d["net_pnl_usd"] is not None
    ]
    denominator = sum(bbo.values())
    return dict(
        day=day,
        phase_seconds=0,
        receipt_sha256=digest(receipt_file.read_bytes()),
        decision_tape_sha256=receipt["sha256"],
        hours=hours,
        archive_rows=observations,
        source_journal_ref=REF,
        source_journal_file=JOURNAL,
        source_journal_sha256=peer_sha,
        markets=len(ids),
        market_classes=dict(classes),
        excluded=excluded,
        markets_with_missing_hours=gaps,
        missing_canonical=sorted(missing_canonical),
        poll_counts=dict(polls),
        triggers=len(decisions),
        unlocated_triggers=hidden,
        fixed_rate="0.01",
        bbo_counts_all_triggers=dict(bbo),
        bbo_denominator=denominator,
        bbo_97pct_all_triggers=bool(
            denominator and bbo["matched"] * 100 >= 97 * denominator
        ),
        fills=len(filled),
        wins=sum(d["won"] is True for d in filled),
        losses=sum(d["won"] is False for d in filled),
        unknown_outcomes=len(filled) - len(resolved),
        known_fills_net_usd=str(sum(resolved, Decimal(0))),
        comparison_rows=rows,
        matched_rows=sum(x["matched"] for x in rows),
        local_without_published_row=[
            d for k, d in sorted(decisions.items()) if k not in peer
        ],
        scope_note=(
            "First date only. Published rows are individually checked. Unlisted local retries have no peer row. Two-date stop and final data-quality gate remain open."
            if day == DAY
            else "Second date only. Local retries absent from the printed table are listed separately; the joint stop is calculated across both dates."
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--journal-repo", type=Path, default=REPO)
    args = parser.parse_args()
    print(
        json.dumps(
            audit(args.root, args.journal_repo),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
