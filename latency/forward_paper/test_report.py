import gzip
import json
import sqlite3
import zlib
from datetime import datetime, timezone

import zstandard

from latency.forward_paper import report as r

DAY = int(datetime(2026, 11, 30, tzinfo=timezone.utc).timestamp() * 1000)
CID = "aaa"
TOK = {"Up": "100", "Down": "200"}


def market():
    return {
        "slug": "slug",
        "event": "slug",
        "condition_id": CID,
        "tokens": TOK,
        "lead": 1,
        "end_ms": DAY + 300000,
    }


def gamma(**updates):
    return dict(
        {
            "slug": "slug",
            "conditionId": CID,
            "closed": True,
            "umaResolutionStatus": "resolved",
            "outcomes": '["Up","Down"]',
            "clobTokenIds": '["100","200"]',
            "outcomePrices": '["0","1"]',
            "events": [
                {
                    "slug": "slug",
                    "eventMetadata": {"priceToBeat": "123", "finalPrice": "121"},
                }
            ],
        },
        **updates,
    )


def add_raw(data, rows, name=None):
    directory = data / "raw"
    directory.mkdir(exist_ok=True)
    p = directory / (name or f"{DAY // 60000}.123.jsonl.gz")
    with gzip.open(p, "wt") as f:
        for row in rows:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
    return p


def test_official_identity_finality_token_and_observation_time():
    q = (CID, "slug", "slug", 1, json.dumps(TOK), DAY + 300000)
    row = r.official(gamma(), q, DAY + 900000)
    assert row["winner_token"] == "200" and row["resolved_ms"] == row["known_at_ms"]
    assert row["resolution_time_basis"] == "first_observed_resolved"
    for v in [
        gamma(closed=False),
        gamma(conditionId="other"),
        gamma(umaResolutionStatus="challenged"),
        gamma(outcomePrices='["0.001","0.999"]'),
        gamma(clobTokenIds='["200","100"]'),
    ]:
        assert not r.official(v, q, DAY + 900000)


def test_closed_file_and_interrupted_tail_coverage_with_unique_decisions(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(r, "protected", lambda: False)
    m = market()
    db = r.database(tmp_path)
    row = dict(
        type="decision",
        lane="paper",
        id="id",
        t_d=DAY + 1000,
        lead=1,
        status="filled",
        market=CID,
        slug="slug",
        event_slug="slug",
        tokens=TOK,
        end_ms=m["end_ms"],
        token="200",
        shares="11",
        cost_usd="10.02",
        fee_usd=".02",
    )
    # Also recovered from the engine even if the async raw write never completed.
    s = sqlite3.connect(tmp_path / "decisions.sqlite")
    s.execute("CREATE TABLE paper_records(id,td,body)")
    s.executemany(
        "INSERT INTO paper_records VALUES(?,?,?)",
        [(row["id"], row["t_d"], zlib.compress(json.dumps(row).encode()))],
    )
    s.commit()
    s.close()
    f = add_raw(
        tmp_path,
        [
            {"type": "startup"},
            {"type": "universe", "lead": 1, "markets": [m]},
            row,
            row,
            {"type": "binance", "data": {"p": 123}},
        ],
    )
    damaged = add_raw(
        tmp_path, [{"type": "market"}], f"{DAY // 60000 + 1}.552.jsonl.gz"
    )
    damaged.write_bytes(damaged.read_bytes()[:-5])
    r.engine_index(tmp_path, db)
    r.raw_index(tmp_path, db, DAY + 500000)
    assert db.execute("SELECT count(*) FROM records").fetchone() == (1,)
    assert db.execute(
        "SELECT count(*) FROM raw_files WHERE err IS NOT NULL"
    ).fetchone() == (1,)
    assert db.execute("SELECT count(*) FROM markets").fetchone() == (1,)
    emitted = []
    monkeypatch.setattr(r, "stamp", lambda: DAY + 900000)
    assert r.next_outcome(db, lambda url: gamma(), emitted.append, DAY + 900000)
    assert emitted[0]["priceToBeat"] == "123" and emitted[0]["finalPrice"] == "121"
    assert not r.next_outcome(db, lambda url: None, emitted.append, DAY + r.DAY)
    text = r.daily_text(db, DAY, DAY + r.DAY)
    assert (
        "0.98" in text
        and "0.41" in text
        and "10.02 / 0.02" in text
        and "Кандидат" in text
    )
    assert f.exists()


def test_missing_event_reference_does_not_invent_an_outcome_price(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(r, "protected", lambda: False)
    monkeypatch.setattr(r.time, "sleep", lambda s: None)
    monkeypatch.setattr(r, "stamp", lambda: DAY + 400000)
    db = r.database(tmp_path)
    r.track(db, CID, "slug", "slug", 1, TOK, DAY)
    events = []

    def fetch(url):
        if "/markets/" in url:
            return gamma(events=[])
        return {
            "slug": "wrong",
            "eventMetadata": {"priceToBeat": 100, "finalPrice": 40},
        }

    r.next_outcome(db, fetch, events.append, DAY + 400000)
    assert (
        len(events) == 1
        and events[0]["type"] == "outcome"
        and "priceToBeat" not in events[0]
    )
    assert db.execute("SELECT ref FROM markets").fetchone() == (None,)


def test_daily_publication_recovers_exact_name_and_body_after_push_failure(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(r, "protected", lambda: False)
    monkeypatch.setattr(r, "JOURNAL", tmp_path)
    (tmp_path / "journal").mkdir()
    db = r.database(tmp_path)
    add_raw(tmp_path, [{"type": "startup"}])
    now = DAY + r.DAY + 300000
    r.raw_index(tmp_path, db, now)
    second = tmp_path / "raw" / f"{DAY // 60000 + 1}.123.jsonl.zst"
    second.write_bytes(zstandard.compress(b'{"type":"market"}\n'))
    r.publish_previous(tmp_path, db, now)
    assert db.execute("SELECT count(*) FROM deliveries").fetchone() == (0,)
    r.raw_index(tmp_path, db, now)
    attempts = []

    def send(repo, branch, paths, message):
        attempts.append((paths[0].name, paths[0].read_text()))
        if len(attempts) == 1:
            raise OSError("network")

    monkeypatch.setattr(r, "publish_files", send)
    import pytest

    with pytest.raises(OSError):
        r.publish_previous(tmp_path, db, DAY + r.DAY + 300000)
    r.publish_previous(tmp_path, db, DAY + r.DAY + 600000)
    r.publish_previous(tmp_path, db, DAY + r.DAY + 700000)
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert "5.2 и 5.3" in attempts[1][1]
    assert "за 2 из 1 440 минут" in attempts[1][1]


def test_corrupt_appended_zstd_frame_is_quarantined_until_complete(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(r, "protected", lambda: False)
    raw = tmp_path / "raw"
    raw.mkdir()
    path = raw / f"{DAY // 60000}.555.jsonl.zst"
    row = json.dumps({"type": "universe", "lead": 1, "markets": [market()]}).encode()
    first = zstandard.compress(row + b"\n")
    second = zstandard.compress(b'{"type":"market"}\n')
    path.write_bytes(first + second[:-1])
    db = r.database(tmp_path)
    now = DAY + 500000
    r.raw_index(tmp_path, db, now)
    assert db.execute("SELECT err,counts FROM raw_files").fetchone() == (
        "EOFError",
        "{}",
    )
    assert db.execute("SELECT count(*) FROM markets").fetchone() == (0,)
    daily = r.daily_text(db, DAY, now)
    assert (
        "за 0 из 1 440 минут" in daily and "Минут с повреждённым окончанием 1" in daily
    )
    with path.open("ab") as file:
        file.write(second[-1:])
    r.raw_index(tmp_path, db, now)
    r.raw_index(tmp_path, db, now)
    [(err, counts)] = db.execute("SELECT err,counts FROM raw_files")
    assert err is None and json.loads(counts) == {"universe": 1, "market": 1}
    assert db.execute("SELECT count(*) FROM markets").fetchone() == (1,)


def test_verified_outcome_survives_reference_refusal_and_restarts_with_same_timestamp(
    tmp_path, monkeypatch
):
    import pytest

    monkeypatch.setattr(r, "protected", lambda: False)
    monkeypatch.setattr(r.time, "sleep", lambda _: None)
    monkeypatch.setattr(r, "stamp", lambda: DAY + 500000)
    db = r.database(tmp_path)
    r.track(db, CID, "slug", "slug", 1, TOK, DAY)

    def fetch(url):
        if "/events/slug/" in url:
            raise OSError("unavailable event metadata")
        return gamma(events=[])

    def interrupted(row):
        raise OSError("writer unavailable")

    with pytest.raises(OSError):
        r.next_outcome(db, fetch, interrupted, DAY + 500000)
    db.close()
    db = r.database(tmp_path)
    log = []
    r.flush_outcomes(db, log.append)
    r.flush_outcomes(db, log.append)
    assert len(log) == 1 and log[0]["known_at_ms"] == DAY + 500000
    assert json.loads(db.execute("SELECT outcome FROM markets").fetchone()[0]) == log[0]
    assert db.execute("SELECT ref FROM markets").fetchone() == (None,)


def test_existing_records_migrate_to_preliminary_and_formal_pnl_is_separate(tmp_path):
    legacy = sqlite3.connect(tmp_path / "reports.sqlite")
    legacy.execute(
        "CREATE TABLE records(id TEXT PRIMARY KEY,td INTEGER, lead INTEGER,status TEXT,cid TEXT,token TEXT,shares REAL,cost REAL,fee REAL)"
    )
    legacy.execute(
        "INSERT INTO records VALUES(?,?,1,'filled',?,?,11,10.02,.02)",
        ("old", DAY + 1000, CID, "200"),
    )
    legacy.commit()
    legacy.close()
    db = r.database(tmp_path)
    for period, fee in ((f"formal-{DAY}", 0.03), (f"formal-{DAY + 1}", 0.04)):
        r.index_record(
            db,
            dict(
                id=period,
                type="decision",
                lead=1,
                t_d=DAY + 2000,
                status="filled",
                market=CID,
                token="100",
                shares="11",
                cost_usd=10 + fee,
                fee_usd=fee,
                study_period=period,
                slug="slug",
                event_slug="slug",
                tokens=TOK,
                end_ms=DAY + 300000,
            ),
        )
    db.execute(
        "UPDATE markets SET outcome=?",
        (json.dumps({"winner_token": "200", "known_at_ms": DAY + 900000}),),
    )
    report = r.daily_text(db, DAY, DAY + r.DAY)
    assert report.count("С начала этой серии") == 3 and report.count("0.98 $ по 1") == 1
    assert "-10.03 $ по 1" in report and "-10.04 $ по 1" in report
    assert {x[0] for x in db.execute("SELECT DISTINCT period FROM records")} == {
        "preliminary",
        f"formal-{DAY}",
        f"formal-{DAY + 1}",
    }


def test_clock_sensitivity_uses_decision_through_execution_and_resolved_net(tmp_path):
    from latency.clock_quality import ClockSeries
    from latency.test_clock_quality import sample

    db = r.database(tmp_path)
    m = market()
    base = dict(
        type="decision",
        lane="paper",
        lead=1,
        status="filled",
        market=CID,
        slug="slug",
        event_slug="slug",
        tokens=TOK,
        end_ms=m["end_ms"],
        token="200",
        shares="11",
        cost_usd="10.02",
        fee_usd=".02",
    )
    for ix, (at, end) in enumerate([(5, 10), (25000, 30000), (55, None)]):
        r.index_record(
            db,
            dict(
                base, id=str(ix), t_d=DAY + at, execution_ms=DAY + end if end else None
            ),
        )
    db.execute(
        "UPDATE markets SET outcome=?",
        (json.dumps(dict(winner_token="200", known_at_ms=DAY + 99000)),),
    )
    clock = ClockSeries(
        [sample(DAY, 15), sample(DAY + 11000, 20), sample(DAY + 36000, 21)]
    )
    text = r.daily_text(db, DAY, DAY + r.DAY, clock)
    assert "в пределах 20 мс 1, превышение 1, без достаточного замера 1" in text
    assert "все 3 дали +2.94 $, из них с подтверждёнными часами 1 дали +0.98 $" in text
