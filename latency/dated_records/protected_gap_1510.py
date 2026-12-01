"""Verify the December 1 planned pause in dated, weather and C-5 capture."""

from contextlib import closing
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path

import zstandard

from latency.rewards.trades import slot_path
from .annual_coverage import CATALOG, digest, stamp
from .annual_signals import universe
from .recorder import Depth, S, entries, replay
from .seattle_clm_1131 import costs
from .seattle_cli_window import readonly
from .settlement_history import versions
from .spotify_gap_0832 import HOME, TWO_DAYS, audit_session

ROOT = HOME.parent
START = "01796128919860339000"
BEFORE = "01796136300037980000"
AFTER = "01796137802257963000"
SOURCE_SEGMENTS = ("1796136483211", "1796137831494")
GRID = 1796137860 * S  # 15:11 UTC.
CLM = Path(__file__).with_name("seattle-clm-1131-20261201.json")


def summarize(books, scope):
    groups = {}
    for role in ("headline", "side"):
        cids = {cid for cid, m in scope.items() if m.get("role") == role}
        seen = cids & books.first_yes.keys()
        valid = cids & books.known_since.keys()
        times = [books.known_since[c] + TWO_DAYS for c in valid]
        groups[role] = dict(
            registered=len(cids),
            ever_seeded=len(seen),
            valid=len(valid),
            first_at=stamp(min(books.first_yes[c] for c in seen)),
            all_seeded_at=stamp(max(books.first_yes[c] for c in seen)),
            first_48h=stamp(min(times)),
            all_48h=stamp(max(times)),
        )
    return groups


def direct_yes(leg, t):
    book = replay(HOME, leg["yes_token"], t)
    if book["state"] != "observed" or book["mirror"]:
        raise ValueError("expected a direct YES book")
    return book


def iem():
    result = {}
    with closing(readonly(ROOT / "iem/evidence.sqlite")) as db:
        db.execute("BEGIN")
        for (pil,) in db.execute("select distinct pil from polls order by pil"):
            rows = []
            for where, order in (
                ("received < 1796136600", "desc"),
                ("received >= 1796137800", "asc"),
            ):
                record = db.execute(
                    f"""select p.sent,p.received,p.body_sha,p.count,m.items,m.sha from polls p
                        join poll_members pm on pm.poll=p.id join membership m on m.sha=pm.members_sha
                        where p.pil=? and {where} order by p.received {order} limit 1""",
                    (pil,),
                ).fetchone()
                sent, rec, h, count, items, membership_sha = record
                if (
                    len(json.loads(items)) != count
                    or sha256(items.encode()).hexdigest() != membership_sha
                ):
                    raise ValueError("IEM membership receipt mismatch")
                rows.append(
                    dict(
                        sent=stamp(round(sent * 1e6) * 1000),
                        received=stamp(round(rec * 1e6) * 1000),
                        body_sha256=h,
                        count=count,
                        membership_sha256=membership_sha,
                    )
                )
            result[pil] = rows
    return result


def source_boundaries():
    feeds = {}
    for name in ("book", "metar", "usgs", "sports", "xtracker"):
        sides = []
        for n, src in enumerate(SOURCE_SEGMENTS):
            p = ROOT.parent / "sources" / src / (name + ".jsonl.gz")
            samples = {}
            with gzip.open(p, "rt") as f:
                for line in f:
                    row = json.loads(line)
                    if (
                        row["t"]
                        not in {
                            "book": {"market", "heartbeat"},
                            "metar": {"poll"},
                            "usgs": {"poll"},
                            "sports": {"segment"},
                            "xtracker": {"source_poll"},
                        }[name]
                    ):
                        continue
                    key = row.get("event") if name == "xtracker" else name
                    if n == 0 or key not in samples:
                        samples[key] = {
                            k: row[k]
                            for k in (
                                "ms",
                                "t",
                                "total",
                                "counter_complete",
                                "reports",
                                "count",
                            )
                            if k in row
                        }
            sides.append(dict(sha256=digest(p), read=samples))
        if sides[0]["read"].keys() != sides[1]["read"].keys():
            raise ValueError("source channels changed")
        gaps = {
            k: sides[1]["read"][k]["ms"] - v["ms"] for k, v in sides[0]["read"].items()
        }
        feeds[name] = dict(before=sides[0], after=sides[1], elapsed_ms=gaps)
    return feeds


def gamma_after():
    page = json.loads(
        gzip.decompress(
            CLM.with_name("precipitation-open-list-1515.json.gz").read_bytes()
        )
    )
    if (
        page["response_sha256"]
        != "4dd1e54eae7b041283da56f2e036fc0a615cc1d9f72a0acbd865641a5dbb9d69"
        or page["next_cursor"] is not None
        or "tag_slug=precipitation&closed=false" not in page["request"]
    ):
        raise ValueError("changed post-pause Gamma receipt")
    ids = [str(e["id"]) for e in page["events"]]
    prior = {}
    for listing in (True, False):
        r = max(
            (
                r
                for r in versions(ROOT, "1283558", listing=listing, changes_only=False)
                if r["received_ms"] < page["received_ms"]
            ),
            key=lambda r: r["received_ms"],
        )
        if (
            r["event"]["closed"]
            or len(r["event"]["markets"]) != 7
            or any(m["closed"] for m in r["event"]["markets"])
        ):
            raise ValueError("previous Seattle state differs")
        prior["list" if listing else "direct"] = dict(
            received_ms=r["received_ms"], response_sha256=r["response_sha256"]
        )
    if "1283558" in ids or "1283557" not in ids:
        raise ValueError("unexpected post-pause open event set")
    return dict(
        received_ms=page["received_ms"],
        source_sha256=page["response_sha256"],
        event_ids=ids,
        previous_seattle_open=prior,
        seattle_winner=None,
    )


def receipt():
    scope = {
        m["condition_id"]: m
        for m in json.loads(gzip.decompress(CATALOG.read_bytes()))["markets"]
        if m["family"] == "spotify_wrapped"
    }
    legs = json.loads(CLM.read_bytes())["sources"]
    all_markets = scope | {
        m["condition_id"]: dict(
            tokens=[m["yes_token"], m["no_token"]], outcomes=["Yes", "No"]
        )
        for m in legs.values()
    }
    folder = HOME / "segments"
    oldfiles = [
        p
        for p in sorted(folder.glob("*.jsonl.zst"))
        if START <= p.name.split(".")[0] <= BEFORE
    ]
    newfile = folder / (AFTER + ".jsonl.zst")
    old = audit_session(
        [p.name.split(".")[0] for p in oldfiles],
        all_markets,
        final_reason="protected_macro_window",
    )
    new = audit_session([AFTER], all_markets)
    if old.first_yes.keys() != new.first_yes.keys():
        raise ValueError("observed cohort changed")
    for books in (old, new):
        if any(books.first_yes[c] != books.first_no[c] for c in books.first_yes):
            raise ValueError("non-simultaneous first direct YES and NO observations")
    a, b = old.confirmed, new.first_wire
    logs = [
        r
        for line in (HOME / "gaps.jsonl").read_text().splitlines()
        if (r := json.loads(line))["since_ns"] == a
    ]
    if (
        [r["kind"] for r in logs] != ["gap_start", "gap_end"]
        or logs[-1]["end_ns"] != b
        or not all(r["reason"] == "protected_macro_window" for r in logs)
    ):
        raise ValueError("unexpected planned gap")
    marks = {name: {GRID - 5 * S, GRID} for name in legs}
    depths = {name: Depth() for name in legs}
    transitions = {name: [] for name in legs}
    for kind, t, _, msg in entries(newfile):
        if kind == "header":
            u = universe(HOME, msg)
            targets = {u.tokens[m["yes_token"]]["i"]: name for name, m in legs.items()}
        if kind == "frame" and t <= GRID:
            changed = set()
            for row in msg:
                if row[0] in ("d", "s") and row[1] in targets:
                    name = targets[row[1]]
                    depths[name].apply(row, t)
                    changed.add(name)
                    if t > GRID - 5 * S:
                        marks[name].add(t)
            for name in changed:
                book = depths[name].levels()
                best = book["asks"][:1] if book is not None else None
                if not transitions[name] or transitions[name][-1][1] != best:
                    transitions[name].append([stamp(t), best])
    outcomes = {}
    for name, m in legs.items():
        if replay(HOME, m["yes_token"], GRID - 60 * S)["state"] != "unknown":
            raise ValueError("unexpected direct book on 15:10 tick")
        window = [
            {Decimal(p): Decimal(q) for p, q in direct_yes(m, t)["asks"]}
            for t in sorted(marks[name])
        ]
        p = min(window[-1]) if window[-1] else None
        q = min(w.get(p, Decimal(0)) for w in window) if p is not None else Decimal(0)
        outcomes[name] = dict(
            post_seed_best_ask_changes_through_1511=transitions[name],
            first_direct_yes_no=stamp(new.first_yes[m["condition_id"]]),
            last_pre_gap_best_yes=direct_yes(m, a)["asks"][:1],
            first_post_gap_best_yes=direct_yes(m, new.first_yes[m["condition_id"]])[
                "asks"
            ][:1],
            stable_best_yes_at_1511=costs({p: q}) | dict(price=str(p)) if q else None,
            decision_1511_window_marks=[stamp(t) for t in sorted(marks[name])],
        )
    # The condition-wide counts cover the two boundary minutes in full.
    files = []
    totals = {name: 0 for name in legs}
    for minute in range(a // (60 * S), b // (60 * S) + 1):
        p = slot_path(ROOT.parent / "rewards", minute)
        packed = p.read_bytes()
        row = json.loads(zstandard.ZstdDecompressor().decompress(packed))
        if (
            not row["complete"]
            or row["minute"] != minute
            or row["bracket_older_s"] >= minute * 60
            or row["bracket_latest_s"] < (minute + 1) * 60
        ):
            raise ValueError("unbracketed public trade minute")
        files.append(p)
        for name, m in legs.items():
            totals[name] += row["counts"].get(m["condition_id"], 0)

    def combined(paths):
        return sha256(
            "".join(p.name + " " + digest(p) + "\n" for p in paths).encode()
        ).hexdigest()

    return dict(
        last_before=stamp(a),
        first_after=stamp(b),
        unknown_ns=b - a,
        logs=logs,
        post_cutoff=stamp(new.confirmed),
        unknown_utc_ticks=(b - 1) // (60 * S) - a // (60 * S),
        pre_files=len(oldfiles),
        raw_files_sha256=combined([CATALOG, CLM, *oldfiles, newfile]),
        spotify_before=summarize(old, scope),
        spotify_after=summarize(new, scope),
        seattle=outcomes,
        public_tape=dict(
            minutes=len(files), counts=totals, combined_sha256=combined(files)
        ),
        iem=iem(),
        gamma_open_list=gamma_after(),
        sources=source_boundaries(),
    )


if __name__ == "__main__":
    print(json.dumps(receipt(), indent=2, ensure_ascii=False, sort_keys=True))
