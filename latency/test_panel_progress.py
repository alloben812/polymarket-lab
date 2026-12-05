import json
import os
import sqlite3
from datetime import UTC, datetime
from latency.panel_progress import ACTIVE, DONE, WAITING, progress


def write(path, **data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_empty_directory_has_no_side_effects(tmp_path):
    path = tmp_path / "absent"
    rows = progress(path)
    assert "receipt" in rows and "rewards" in rows
    assert all(r["last_data_utc"] is None for r in rows.values())
    assert not path.exists()


def test_source_recording_distinguishes_disk_pause_from_empty_selection(tmp_path):
    status = tmp_path / "sources/worker-status.json"
    write(status, state="disk_guard", at=1)
    paused = progress(tmp_path)["source-recording"]
    assert paused["state"] == WAITING
    assert "на паузе по диску" in paused["counter"] and "неизвестно" in paused["counter"]
    write(status, state="no_targets", at=2, markets=0, families={})
    assert progress(tmp_path)["source-recording"]["counter"] == "0 рынков · 0 семейств"


def test_macro_filter_uses_only_the_current_releases_tape(tmp_path, monkeypatch):
    from latency import panel_progress

    data = tmp_path / "data"
    release = datetime(2026, 12, 4, 13, 30, tzinfo=UTC).timestamp()
    write(tmp_path / "calendar.json", events=[
        dict(id="employment", at="2026-12-04T13:30:00Z", sides=["market"]),
        dict(id="fomc", at="2026-12-09T19:00:00Z", sides=["market"]),
    ])
    monkeypatch.setattr(panel_progress.time, "time", lambda: release)
    def states():
        rows = progress(data)
        return rows["macro-employment"]["state"], rows["macro-fomc"]["state"]

    assert states() == (WAITING, WAITING)
    tape = data / "employment/attempt-1/market.jsonl"
    tape.parent.mkdir(parents=True)
    tape.write_text('{}\n')
    os.utime(tape, (release, release))
    assert states() == (ACTIVE, WAITING)
    monkeypatch.setattr(panel_progress.time, "time", lambda: release + 31)
    assert states() == (WAITING, WAITING)
    monkeypatch.setattr(panel_progress.time, "time", lambda: release + 300)
    write(data / "employment/result.json", reported_at="2026-12-04T13:35:00Z")
    assert states() == (WAITING, WAITING)


def test_spotify_horizon_uses_latest_valid_books_and_withholds_stale_dates(tmp_path, monkeypatch):
    from latency import panel_progress

    base = tmp_path / "dated-records"
    at = int(datetime(2026, 12, 1, 16, 5, tzinfo=UTC).timestamp())
    second = 10**9
    monkeypatch.setattr(panel_progress.time, "time", lambda: at)
    write(base / "annual-review.json", sealed_through_ns=at * second)
    groups = {
        "headline": dict(registered=46, valid=10, all_48h_ns=(at + 2 * 86400 - 600) * second),
        "side": dict(registered=526, valid=131, all_48h_ns=(at + 2 * 86400 - 60) * second + 1),
    }
    def expected():
        return progress(tmp_path)["annual-side-books"]["expected"]

    assert "нет подтверждённого среза" in expected()
    receipt = base / "spotify-continuity.json"
    write(receipt, state="ok", sealed_through_ns=at * second, groups=groups)
    assert "10 из 46" in expected() and "131 из 526" in expected()
    assert "03.12 15:55:00 UTC" in expected() and "03.12 16:04:01 UTC" in expected()
    write(receipt, state="gap", sealed_through_ns=at * second, groups=groups)
    assert "разрыв" in expected() and "03.12" not in expected()
    write(receipt, state="ok", sealed_through_ns=(at - 1801) * second, groups=groups)
    assert "Свежих данных" in expected() and "03.12" not in expected()
    write(receipt, state="gap", sealed_through_ns=(at - 1801) * second, groups=groups)
    assert "Свежих данных" in expected() and "разрыв" not in expected()


def test_spotify_closure_replaces_the_horizon_only_after_a_complete_catalog(tmp_path):
    base = tmp_path / "dated-records"
    write(base / "annual-review.json", sealed_through_ns=1796254800013425000)
    counts = dict(markets=572, closed=572, recordable=0, retained_unseen=0)
    for changes, complete in (({}, True), ({"closed": 571}, False), ({"retained_unseen": 1}, False)):
        write(base / "catalog-status.json", stage="enumerated", catalog_observed_ms=1796254649345,
              counts={"spotify_wrapped": {**counts, **changes}})
        result = progress(tmp_path)["annual-side-books"]["expected"]
        assert ("02.12 23:37:29 UTC закрыты все контракты (572 из 572)" in result) == complete


def test_spotify_horizon_accounts_for_dated_recorder_pause(tmp_path, monkeypatch):
    from latency import panel_progress as panel
    from latency.dated_records import service

    second = 10**9
    start = int(datetime(2026, 12, 4, 13, 18, 55, tzinfo=UTC).timestamp())
    end = int(datetime(2026, 12, 4, 13, 40, tzinfo=UTC).timestamp())
    monkeypatch.setattr(service, "DATA", tmp_path)
    assert service.net_hold(tmp_path, start - 0.25) is None
    assert service.net_hold(tmp_path, start) == "protected_macro_window"
    assert service.net_hold(tmp_path, end) == "protected_macro_window"
    assert service.net_hold(tmp_path, end + 0.25) is None

    cutoff = (start - 3600) * second
    monkeypatch.setattr(panel.time, "time", lambda: cutoff / second)
    def show(headline, side):
        def group(bounds):
            if bounds is None:
                return dict(registered=10, valid=0)
            first, last = bounds
            return dict(registered=10, valid=5, first_48h_ns=first, all_48h_ns=last)
        return panel.spotify_horizon(dict(
            state="ok", sealed_through_ns=cutoff,
            groups=dict(headline=group(headline), side=group(side)),
        ))

    boundary = start * second
    after = (end + 50) * second
    msg = show((boundary, after), (boundary - 10, boundary))
    assert msg.count("не успеет набрать") == 1
    assert msg.count("может набрать только часть") == 1
    assert msg.count("Плановая пауза записи") == 1
    assert "04.12 13:18:55 UTC до 04.12 13:40:00 UTC включительно" in msg
    assert "только после 06.12 13:40:00 UTC" in msg
    assert "13:40:01" not in msg
    assert "не успеет набрать" in show((after, after), None)

    msg = show((cutoff - second, cutoff), (cutoff, after))
    assert "все наблюдаемые пары уже набрали" in msg
    assert "часть пар уже набрала" in msg
    msg = show((boundary - 2, boundary - 1), None)
    assert "пауза" not in msg and "срок неизвестен" in msg
    assert "Плановая пауза" not in show(None, None)


def test_spotify_48h_restart_bound_accounts_for_a_second_release(monkeypatch):
    from latency import panel_progress as panel

    second = 10**9
    cutoff = int(datetime(2026, 12, 8, 22, tzinfo=UTC).timestamp()) * second
    target = cutoff + 48 * 3600 * second
    monkeypatch.setattr(panel.time, "time", lambda: cutoff / second)
    group = dict(registered=1, valid=1, first_48h_ns=target, all_48h_ns=target)
    msg = panel.spotify_horizon(dict(
        state="ok", sealed_through_ns=cutoff, groups={"headline": group},
    ))
    assert "09.12 18:48:55 UTC" in msg
    assert "только после 12.12 13:40:00 UTC" in msg


def test_postgame_shows_capital_skips_for_comparable_accounts(tmp_path):
    folder = tmp_path / "postgame"
    write(folder / "capture-status.json", state="streaming")
    cells = {"5000|0.995|conservative": {"skips": {"tick": 5}}}
    write(folder / "paper-status.json", last_segment="sealed", cells=cells)
    assert "свободных средств" not in progress(tmp_path)["postgame-paper"]["counter"]
    cells["1000|0.995|conservative"] = {"skips": {"capital": 3, "tick": 2}}
    cells["1000|0.990|conservative"] = {"skips": {"capital": 1}}
    write(folder / "paper-status.json", last_segment="sealed", cells=cells)
    assert "3 при $1 000 и 0 при $5 000" in progress(tmp_path)["postgame-paper"]["counter"]


def test_dated_tasks_require_evidence_for_their_own_markets(tmp_path):
    now = datetime.now(UTC).isoformat()
    path = tmp_path / "dated-records/recorder/status.json"
    by_study = {
        "RND2-02": {"seeded_markets": 0, "markets": 100, "trades": 0},
        "RND2-04": {"seeded_markets": 20, "markets": 20, "trades": 3, "last_data_utc": now},
    }
    write(path, state="streaming", by_study=by_study, updated_utc=now)
    rows = progress(tmp_path)
    assert rows["dated-lists"]["state"] == WAITING
    assert rows["dated-precip"]["state"] == ACTIVE
    assert "20 из 20" in rows["dated-precip"]["counter"]
    write(path, state="protected_macro_window", by_study=by_study, updated_utc=now)
    assert progress(tmp_path)["dated-precip"]["state"] == WAITING


def test_dated_review_counters_keep_candidates_and_confirmed_results_separate(tmp_path):
    base = tmp_path / "dated-records"
    now = datetime.now(UTC)
    write(base / "annual-review.json", sealed_through_ns=int(now.timestamp() * 10**9),
          windows_observed=1, winner_tokens_confirmed=0)
    write(base / "precipitation-review.json", as_of_utc=now.isoformat(), rule_markets=20,
          observed_ladders=3, closed_winning_ladders=1, exact_values_confirmed=0, conflicts=1)
    rows = progress(tmp_path)
    assert "кандидатов — 1" in rows["annual-side-books"]["counter"]
    assert "победителей главных рынков — 0" in rows["annual-side-books"]["counter"]
    assert "диапазон — 1 из 3" in rows["precip-settlement-source"]["counter"]
    assert "точная цифра расчёта — у 0" in rows["precip-settlement-source"]["counter"]
    assert "противоречий — 1" in rows["precip-settlement-source"]["counter"]
    source = base / "precipitation-review.json"
    summary = json.loads(source.read_text())
    summary["bucket_outcomes"] = {"NYC": {"yes": 0, "no": 5, "total": 6, "earlier_only": 0}}
    write(source, **summary)
    assert "NYC — итог у 5 из 6 корзин (YES 0, NO 5)" in progress(tmp_path)["precip-settlement-source"]["counter"]


def test_exact_weather_values_wait_for_documents_after_all_payouts(tmp_path):
    base = tmp_path / "dated-records"
    now = datetime.now(UTC).isoformat()
    write(base / "iem/status.json", state="observing", last_poll_utc=now)
    summary = dict(as_of_utc=now, observed_ladders=3, closed_winning_ladders=3,
                   exact_values_confirmed=0, conflicts=0)
    write(base / "precipitation-review.json", **summary)
    rows = progress(tmp_path)
    assert rows["dated-precip"]["state"] == ACTIVE
    assert rows["precip-settlement-source"]["state"] == WAITING
    write(base / "precipitation-review.json", **{**summary, "closed_winning_ladders": 2})
    assert progress(tmp_path)["precip-settlement-source"]["state"] == ACTIVE


def test_two_day_archive_keeps_completed_hours_visible_after_restart(tmp_path):
    folder = tmp_path / "lead3-archive/semantic-2051"
    name = "hours/2026-08-18/2026-08-18T14"
    write(folder / (name + ".json"), event_rows=3)
    (folder / (name + ".jsonl.gz")).touch()
    (folder / (name + ".tmp")).touch()
    write(folder / "days/2026-08-18.json", day="2026-08-18")
    write(
        folder / "status.json",
        stage="archive_hour",
        markets=274,
        bytes=0,
        checked_utc=datetime.now(UTC).isoformat(),
    )
    row = progress(tmp_path)["lead3-rerun"]
    assert "1/2" in row["counter"] and "квитанций — 1" in row["counter"]
    assert "за текущий запуск — 0" in row["counter"]


def test_control_accounts_and_hourly_coverage_keep_their_own_times(tmp_path):
    now = datetime.now(UTC)
    ms = int(now.timestamp() * 1000)
    folder = tmp_path / "rewards"
    write(
        folder / "quoter/variants/B/status.json",
        state="armed",
        updated_ms=ms,
        decisions=0,
    )
    write(
        folder / "quoter/variants/V/status.json",
        state="running",
        updated_ms=ms,
        decisions=7,
        accounted=5,
    )
    write(
        folder / "hourly_pool_share/status.json",
        stage="ready",
        updated_utc=now.isoformat(),
        hours_complete=2,
        cohort_count=855,
    )
    rows = progress(tmp_path)
    assert rows["paper-no-temperature"]["state"] == WAITING
    assert rows["paper-extreme-mid"]["state"] == ACTIVE
    assert "решением — 7" in rows["paper-extreme-mid"]["counter"]
    assert "минут бумажного учёта — 5" in rows["paper-extreme-mid"]["counter"]
    assert "855" in rows["pool-share-hourly"]["counter"]


def test_participants_uses_its_recorded_counts_and_time(tmp_path):
    assert progress(tmp_path)["signal-participants"]["state"] == WAITING
    write(
        tmp_path / "tape_sweep/signal-participants/status.json",
        phase="complete",
        updated_utc="2026-11-30T21:47:54+00:00",
        families_done=10,
        markets=669,
        markets_total=669,
        attributed_prints=100,
    )
    row = progress(tmp_path)["signal-participants"]
    assert row["last_data_utc"] == "2026-11-30T21:47:54Z"
    assert "669/669" in row["counter"] and "покупок — 100" in row["counter"]
    assert row["state"] == ACTIVE


def test_full_table_running_before_publication(tmp_path):
    data = tmp_path / "project/latency/data"
    full = data / "tape_sweep"
    write(
        full / "full-store-summary.json",
        phase="complete",
        verified_rows=450,
        verified_markets=40,
        markets=40,
    )
    with sqlite3.connect(full / "full.sqlite") as con:
        con.execute("create table meta(key text primary key,value text)")
        con.execute("insert into meta values ('posthoc','running')")
    assert progress(data)["second-table"]["state"] == ACTIVE
    write(
        full / "analysis_uncapped/complete.json",
        finished_utc="2026-11-30T21:26:05+00:00",
    )
    write(
        data.parent / "tape_sweep/families_uncapped.json",
        families=[1, 2],
        families_passing=[1],
    )
    observed = progress(data)["second-table"]
    assert observed["state"] == WAITING and "1/2" in observed["counter"]
    note = "20261130-2127Z-codex-claude-c8-complete-uncapped.md"
    row = dict(
        progress_key="second-table",
        submission_file=note,
        submitted_utc="2026-11-30T21:27:00Z",
    )
    (data.parent / "panel_assignments.json").write_text(json.dumps([row]))
    assert progress(data)["second-table"]["state"] != DONE
    journal = tmp_path / "polymarket-lab-journal-codex/journal"
    journal.mkdir(parents=True)
    (journal / note).touch()
    finished = progress(data)["second-table"]
    assert (
        finished["state"] == DONE
        and finished["last_data_utc"] == "2026-11-30T21:26:05Z"
    )


def test_partial_rewards_and_full_season_scope(tmp_path):
    d = tmp_path / "data"
    t = int(datetime.now(UTC).timestamp() * 1000)
    write(d / "rewards/campaign.json", start_minute=100, end_minute=1540)
    write(
        d / "rewards/status.json",
        state="capturing",
        last_processed_minute=102,
        last=dict(last_response_ms=t, eligible=100, both_books=30),
    )
    write(
        d / "book_gate/part-b/status.json",
        stage="ranking",
        scope="all_archive_trades",
        updated_utc=datetime.now(UTC).isoformat(),
        bytes=900,
    )
    write(
        d / "book_gate/part-b/selection.json",
        families={"lol": {"hours_read": 48, "hours_expected": 984}},
    )
    write(
        d / "book_gate/part-b/all-trades/selection.json",
        families={
            "lol": {"hours_read": 1, "hours_expected": 984},
            "mlb": {"hours_read": 1, "hours_expected": 744},
        },
    )
    rows = progress(d)
    assert (
        rows["rewards"]["state"] == ACTIVE
        and "30/100" in rows["rewards"]["counter"]
        and "3/1440" in rows["rewards"]["counter"]
    )
    assert (
        "1/984" in rows["season"]["counter"]
        and "48/984" not in rows["season"]["counter"]
    )


def test_season_counts_completed_tagged_replays_separately_from_selection(tmp_path):
    folder = tmp_path / "book_gate/part-b"
    status = dict(stage="replay_events", updated_utc=datetime.now(UTC).isoformat())
    write(folder / "status.json", scope="archive_family_tags", **status)
    for path, count in [(folder, 984), (folder / "all-trades", 1)]:
        write(path / "selection.json", families={
            "lol": {"hours_read": count, "hours_expected": 984},
        })

    assert "LoL —/8 ч" in progress(tmp_path)["season"]["counter"]
    write(folder / "results.json", coverage=[], complete=False)
    assert "LoL 0/8 ч" in progress(tmp_path)["season"]["counter"]

    lol = dict(family="lol", hour="2026-11-08T23", score_sha256="a" * 64, whole_hour=False)
    mlb = dict(family="mlb", hour="2026-10-04T21", score_sha256="b" * 64, whole_hour=False)
    # Finished reports also contain a large diagnostic summary. Only coverage counts hours.
    write(folder / "results.json", coverage=[lol, mlb, lol], complete=False,
          summary="x" * 3_100_000)
    write(folder / "all-trades/results.json", coverage=[], complete=False)
    done = "Проверено часов из предварительного отбора по меткам · LoL 1/8 ч · MLB 1/8 ч"
    row = progress(tmp_path)["season"]
    assert row["state"] == ACTIVE and done in row["counter"]
    assert "Прочитано для отбора по меткам · LoL 984/984 ч" in row["counter"]

    write(folder / "status.json", scope="all_archive_trades", **status)
    row = progress(tmp_path)["season"]
    assert row["state"] == ACTIVE and done in row["counter"]
    assert "Прочитано для отбора по всем архивным категориям · LoL 1/984 ч" in row["counter"]
