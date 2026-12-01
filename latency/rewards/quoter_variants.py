"""Prospective C-13 accounts from the coordinator's 2026-11-30 23:32 UTC request."""

from datetime import UTC, datetime
from hashlib import sha256
import json
from .quoter_store import pack, unpack
from latency.run import write_json

START = int(datetime(2026, 12, 1, tzinfo=UTC).timestamp() // 60)
RULE = "20261130-2332Z-claude-codex-rewards-tests-results-and-paper-accounts.md"
STRATEGIES = ("B", "V")
DESCRIPTIONS = {
    "B": "exclude weather-temperature at hourly selection; unknown family cannot qualify",
    "V": "hourly public YES best bid/ask midpoint <= 0.10 or >= 0.90, endpoints inclusive",
}


def account_home(home, strategy):
    return home if strategy == "A" else home / "variants" / strategy


def campaigns(home):
    out = {}
    for name in ("A", *STRATEGIES):
        dest = account_home(home, name)
        plan = dest / "campaign.json"
        if name in STRATEGIES:
            fixed = dict(
                strategy=name,
                start_minute=START,
                budget_per_model=200,
                rule=RULE,
                selection=DESCRIPTIONS[name],
            )
            if not plan.exists():
                dest.mkdir(parents=True, exist_ok=True, mode=0o700)
                write_json(plan, fixed)
            elif json.loads(plan.read_bytes()) != fixed:
                raise ValueError(f"paper campaign {name} differs from its registration")
        out[name] = (dest, json.loads(plan.read_bytes()))
    return out


def qualifies(row, strategy):
    if strategy == "B":
        return row.get("family") not in (
            None,
            "",
            "unknown-metadata",
            "weather-temperature",
        )
    if strategy == "V":
        mid = row.get("mid")
        return mid is not None and (0 <= mid <= 0.10 or 0.90 <= mid <= 1)
    raise ValueError("unknown account strategy")


def commit_intent(db, tick, payload, clock):
    """Acknowledge the content hash only after SQLite has durably committed it."""
    digest = sha256(pack(payload)).hexdigest()
    with db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS intent_commitments (minute INTEGER PRIMARY KEY, sha256 TEXT NOT NULL)"
        )
        db.execute(
            "INSERT OR IGNORE INTO intent_commitments VALUES(?,?)", (tick, digest)
        )
    persisted_ms = clock()
    (recorded,) = db.execute(
        "SELECT sha256 FROM intent_commitments WHERE minute=?", (tick,)
    ).fetchone()
    if (
        recorded != digest
        or not payload["evaluated_ms"] <= persisted_ms < tick * 60_000
    ):
        return None
    return dict(intent_sha256=digest, intent_persisted_ms=persisted_ms)


def verify_decision(db, tick, raw, observed, reason, strategy):
    d = unpack(raw)
    if reason != "sealed":
        return d
    if max(observed, d["evaluated_ms"]) >= tick * 60_000:
        raise ValueError("decision was not observed before its boundary")
    if strategy != "A":
        base = {
            k: v
            for k, v in d.items()
            if k not in ("intent_sha256", "intent_persisted_ms")
        }
        actual = sha256(pack(base)).hexdigest()
        if (
            db.execute(
                "SELECT sha256 FROM intent_commitments WHERE minute=?", (tick,)
            ).fetchone()
            != (actual,)
            or actual != d["intent_sha256"]
            or not d["evaluated_ms"] <= d["intent_persisted_ms"] < tick * 60_000
        ):
            raise ValueError("decision differs from the pre-boundary commitment")
    return d


def verify_intents(db):
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='intent_commitments'"
    ).fetchone():
        return
    query = """SELECT d.minute,d.payload,c.sha256 FROM decisions d LEFT JOIN intent_commitments c USING(minute)
               WHERE d.reason='sealed' ORDER BY d.minute"""
    for tick, raw, recorded in db.execute(query):
        payload = unpack(raw)
        persisted = payload.pop("intent_persisted_ms", None)
        digest = payload.pop("intent_sha256", None)
        if (
            recorded != digest
            or digest != sha256(pack(payload)).hexdigest()
            or persisted is None
            or not payload["evaluated_ms"] <= persisted < tick * 60_000
        ):
            raise ValueError(
                f"variant intent or pre-boundary acknowledgement differs in minute {tick}"
            )
