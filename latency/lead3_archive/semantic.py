"""Independent 2051Z semantic-scope repeat, limited to two August end dates."""

from datetime import date, datetime, UTC, timedelta
from decimal import Decimal
from hashlib import sha256
import fcntl
import json
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.error import HTTPError
import re
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from latency.book_gate.part_b_net import Reader
from latency.forward_paper.universe import stamp
from latency.market_capture import parse_array
from latency.run import write_json
from .net import BASE
from .catalog import database

OUT = BASE / "semantic-2051"
DAYS = [date(2026, 8, 18), date(2026, 8, 19)]
DATE = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)-\d{1,2}(?:-20\d{2})?"
UNIT = r"\d+(?:(?:pt|[pk.])\d+)?[kmb]?"
TOKEN = r"[a-z][a-z0-9]*(?:-(?:cash|classic|coin))?"
NAMES = {
    "bitcoin": "BTC",
    "ethereum": "ETH",
    "bitcoin-cash": "BCH",
    "ethereum-classic": "ETC",
    "solana": "SOL",
    "dogecoin": "DOGE",
    "ripple": "XRP",
    "hyperliquid": "HYPE",
}
NY = ZoneInfo("America/New_York")
TAGS = (
    "multi-strikes",
    "neg-risk",
    "hit-price",
    "daily",
    "up-or-down",
    "crypto-prices",
    "crypto",
)


def classify(e, m):
    tags = {t["slug"].lower() for t in e.get("tags", [])}
    if not tags & {"crypto", "crypto-prices"}:
        return None
    slug = m["slug"].lower()
    end = stamp(m.get("endDate"))
    if end is None:
        return None
    forms = [
        ("above", rf"({TOKEN})-above-({UNIT})-on-({DATE})"),
        (
            "between",
            rf"will-the-price-of-({TOKEN})-be-between-({UNIT})-(?:and-)?({UNIT})-on-({DATE})",
        ),
        (
            "between-tail",
            rf"will-the-price-of-({TOKEN})-be-(?:less-than|greater-than|above|below|at-least|at-most)-({UNIT})-on-({DATE})",
        ),
        ("reach", rf"will-({TOKEN})-reach-({UNIT})-on-({DATE})"),
        ("dip", rf"will-({TOKEN})-dip-to-({UNIT})-on-({DATE})"),
    ]
    kind = asset = None
    for name, pattern in forms:
        match = re.fullmatch(pattern, slug)
        if match:
            kind, asset = name, match[1]
            break
    if not kind:
        if set(parse_array(m.get("outcomes", []))) != {"Up", "Down"}:
            return None
        start = stamp(e.get("startTime") or m.get("eventStartTime"))
        if start is None or end - start != 86400000:
            return None
        for text in (
            slug,
            e.get("slug", ""),
            m.get("question", ""),
            e.get("title", ""),
        ):
            match = re.match(
                rf"^({TOKEN})[- ]+(?:up-or-down|up or down|updown)\b", text.lower()
            )
            if match:
                break
        if not match:
            return None
        kind, asset = "daily-updown", match[1]
    if (
        kind == "above"
        and "multi-strikes" not in tags
        or kind in ("reach", "dip")
        and "hit-price" not in tags
    ):
        return None
    return kind, NAMES.get(asset, asset.upper()), end


def convert(e, m):
    scope = classify(e, m)
    if scope is None:
        return None
    kind, asset, end = scope
    cid = m["conditionId"].lower()
    outcomes = parse_array(m["outcomes"])
    tokens = parse_array(m["clobTokenIds"])
    if (
        not re.fullmatch("0x[a-f0-9]{64}", cid)
        or len(set(tokens)) != 2
        or len(tokens) != 2
        or len(set(outcomes)) != 2
        or len(outcomes) != 2
    ):
        raise ValueError("invalid binary identity")
    prices = [Decimal(str(v)) for v in parse_array(m.get("outcomePrices", []))]
    winner = (
        outcomes[prices.index(1)]
        if m.get("closed") and sorted(prices) == [0, 1]
        else None
    )
    return dict(
        condition_id=cid,
        slug=m["slug"],
        asset=asset,
        semantic_class=kind,
        cluster=f"{asset} {datetime.fromtimestamp(end / 1000, NY).date()}",
        end_ms=end,
        close_ms=stamp(m.get("closedTime")),
        outcomes=outcomes,
        tokens=tokens,
        winner=winner,
        min_size=str(m.get("orderMinSize") or 5),
        actual_fee=(m.get("feeSchedule") or {}).get("rate"),
        fixed_rate="0.01",
        series=e.get("seriesSlug"),
        resolution_source=m.get("resolutionSource"),
        event_slug=e["slug"],
    )


def discover(db, r, day, update):
    for tag in TAGS:
        for closed in (True, False):
            cursor = ""
            while True:
                old = db.execute(
                    "SELECT next FROM pages WHERE day=? AND tag=? AND closed=? AND cursor=?",
                    (str(day), tag, closed, cursor),
                ).fetchone()
                if old:
                    if old[0]:
                        cursor = old[0]
                        continue
                    break
                update(stage="gamma", day=str(day), tag=tag, closed=closed)
                params = dict(
                    tag_slug=tag,
                    closed=str(closed).lower(),
                    order="id",
                    ascending="true",
                    limit=100,
                    end_date_min=str(day) + "T00:00:00Z",
                    end_date_max=str(day + timedelta(days=1)) + "T00:00:00Z",
                )
                if cursor:
                    params["after_cursor"] = cursor
                raw = r.fetch(
                    "https://gamma-api.polymarket.com/events/keyset?"
                    + urlencode(params),
                    90_000_000,
                )
                obj = json.loads(raw)
                nxt = obj.get("next_cursor") or ""
                matches = 0
                if nxt and (
                    not obj["events"]
                    or nxt == cursor
                    or db.execute(
                        "SELECT 1 FROM pages WHERE day=? AND tag=? AND closed=? AND cursor=?",
                        (str(day), tag, closed, nxt),
                    ).fetchone()
                ):
                    raise ValueError("Gamma cursor repeated")
                with db:
                    for e in obj["events"]:
                        for m in e.get("markets", []):
                            item = convert(e, m)
                            if (
                                not item
                                or datetime.fromtimestamp(
                                    item["end_ms"] / 1000, UTC
                                ).date()
                                != day
                            ):
                                continue
                            matches += 1
                            db.execute(
                                "INSERT OR REPLACE INTO markets VALUES(?,?,?)",
                                (
                                    item["condition_id"],
                                    item["end_ms"],
                                    json.dumps(item, sort_keys=True),
                                ),
                            )
                    db.execute(
                        "INSERT INTO pages VALUES(?,?,?,?,?,?,?,?)",
                        (
                            str(day),
                            tag,
                            closed,
                            cursor,
                            nxt,
                            len(obj["events"]),
                            matches,
                            sha256(raw).hexdigest(),
                        ),
                    )
                if not nxt:
                    break
                cursor = nxt
    with db:
        db.execute("INSERT OR REPLACE INTO days VALUES(?,1)", (str(day),))


def run():
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / "days").mkdir(exist_ok=True)
    with (
        (OUT / "worker.lock").open("a") as lk,
        database(OUT / "catalog-v2.sqlite") as db,
    ):
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
        state = dict(pid=os.getpid(), scope="2051Z", utc_dates=list(map(str, DAYS)))

        def update(**kw):
            state.update(
                **kw, checked_utc=datetime.now(UTC).isoformat(timespec="seconds")
            )
            write_json(OUT / "status.json", state)

        r = Reader("c10-2051")
        r.progress = lambda **kw: update(**kw)
        try:
            for d in DAYS:
                discover(db, r, d, update)
            update(
                stage="catalog_ready",
                markets=db.execute("SELECT count(*) FROM markets").fetchone()[0],
            )
            from .semantic_replay import replay

            replay(db, r, update)
        except (ValueError, KeyError, TypeError, PermissionError, HTTPError) as exc:
            reason = (
                f"HTTP {exc.code}" if isinstance(exc, HTTPError) else str(exc)[:200]
            )
            update(stage="needs_review", error=reason)


def arm():
    from latency.book_gate.part_b import ROOT

    label = "lab.polymarket.c10-semantic-2051"
    py = ROOT / "latency/.venv/bin/python"
    site = subprocess.check_output(
        [
            shutil.which("uv"),
            "run",
            "--offline",
            "--isolated",
            "--no-project",
            "--python",
            str(py),
            "--with",
            "pyarrow==20.0.0",
            "python",
            "-c",
            "import pathlib,pyarrow;print(pathlib.Path(pyarrow.__file__).resolve().parents[1])",
        ],
        text=True,
    ).strip()
    config = dict(
        Label=label,
        ProgramArguments=[str(py), "-m", "latency.lead3_archive.semantic"],
        WorkingDirectory=str(ROOT),
        EnvironmentVariables=dict(
            PYTHONPATH=site, OMP_NUM_THREADS="1", ARROW_NUM_THREADS="1"
        ),
        RunAtLoad=True,
        KeepAlive={"SuccessfulExit": False},
        ThrottleInterval=60,
        Nice=10,
        LowPriorityIO=True,
        Umask=0o077,
        StandardOutPath=str(OUT / "worker.out"),
        StandardErrorPath=str(OUT / "worker.err"),
    )
    path = Path.home() / "Library/LaunchAgents" / (label + ".plist")
    OUT.mkdir(exist_ok=True, parents=True)
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists() and plistlib.loads(path.read_bytes()).get(
        "WorkingDirectory"
    ) != str(ROOT):
        raise ValueError("existing login agent belongs to another installation")
    temp = path.with_suffix(".tmp")
    temp.write_bytes(plistlib.dumps(config))
    temp.chmod(0o600)
    temp.replace(path)
    domain = f"gui/{os.getuid()}"
    if subprocess.run(
        ["launchctl", "print", domain + "/" + label], capture_output=True
    ).returncode:
        subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["arm"]:
        arm()
    elif sys.argv[1:] in ([], ["run"]):
        run()
    else:
        raise SystemExit("usage: semantic [arm|run]")
