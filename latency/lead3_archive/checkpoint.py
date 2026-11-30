"""Recheck the primary archive verdict as new sealed evidence arrives."""

from contextlib import closing
from datetime import date, timedelta
from hashlib import sha256
import fcntl
import json
from pathlib import Path
import sqlite3

from latency.run import write_json
from .net import DATA, protect
from .report import report


def inputs(data):
    days = sorted((data / "days").glob("????-??-??.json"))
    if not days:
        return None
    digest = sha256()

    def include(value):
        digest.update(json.dumps(value, separators=(",", ":")).encode() + b"\n")

    # Changed scoring code, receipt, boundary or tape must invalidate a cached count.
    for p in sorted(Path(__file__).parent.glob("*.py")):
        if not p.name.startswith("test_"):
            include([p.name, sha256(p.read_bytes()).hexdigest()])
    bounds = data / "archive-boundaries.json"
    include(sha256(bounds.read_bytes()).hexdigest() if bounds.is_file() else None)
    for p in days:
        receipt = p.read_bytes()
        name = json.loads(receipt)["decision_file"]
        if Path(name).name != name or name != p.stem + ".decisions.jsonl.gz":
            raise ValueError("decision file does not belong to sealed date")
        stat = (p.parent / name).stat()
        include([p.name, sha256(receipt).hexdigest(), stat.st_size, stat.st_mtime_ns])
    until = date.fromisoformat(days[-1].stem) + timedelta(days=1)
    uri = (data / "catalog.sqlite").resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        db.execute("BEGIN")
        include(
            db.execute(
                "SELECT day FROM days WHERE day<=? ORDER BY day", (str(until),)
            ).fetchall()
        )
        include(db.execute("SELECT count(*) FROM rejected").fetchone()[0])
    return digest.hexdigest()


def observe(data=DATA, score=report):
    data.mkdir(parents=True, exist_ok=True)
    dest = data / "primary-checkpoint.json"
    with (data / "primary-checkpoint.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"state": "checking"}
        fingerprint = inputs(data)
        if fingerprint is None:
            return {"state": "waiting_for_sealed_day", "days_processed": 0}
        previous = json.loads(dest.read_bytes()) if dest.is_file() else {}
        if previous.get("fingerprint") == fingerprint:
            result = previous["report"]
            state = "unchanged"
        else:
            protect()
            result = score(0)
            if inputs(data) != fingerprint:
                return {"state": "evidence_changed_during_check"}
            write_json(dest, dict(fingerprint=fingerprint, report=result))
            state = "checked"
        return dict(
            state=state,
            days_processed=result["days_processed"],
            verdict=result["verdict"],
            filled=result["sample"]["filled"],
            losses=result["sample"]["losses"],
        )


if __name__ == "__main__":
    print(json.dumps(observe(), allow_nan=False))
