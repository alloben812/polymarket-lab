import os

import pytest

from latency import status


@pytest.fixture
def source_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(status, "DATA", tmp_path)
    monkeypatch.setattr(status, "HERE", tmp_path)
    monkeypatch.setattr(status, "JOURNAL_FILES", tmp_path)
    monkeypatch.setattr(status, "jobs", lambda: {"c5-sources": 42})
    monkeypatch.setattr(status.time, "time", lambda: 1800)
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "worker-status.json").write_text('{"state":"recording"}')
    return sources


def source_row():
    return next(
        row for row in status.snapshot()["items"] if row["name"] == "Источники и стаканы"
    )


def test_interval_rotation(source_dir):
    assert source_row()["state"] == "пока нет данных"
    previous = source_dir / "1180000"
    previous.mkdir()
    old_book = previous / "book.jsonl.gz"
    old_book.touch()
    os.utime(old_book, (1780, 1780))
    (previous / "done.json").write_text('{"end":1781000,"errors":[]}')

    def assert_waiting():
        row = source_row()
        assert row["state"] == "ждёт следующей записи стакана"
        assert row["tone"] == "idle"
        assert row["last"] == status.local(1781)
        assert "конец последнего завершённого интервала" in row["detail"]

    assert_waiting()
    old_book.unlink()  # The daily reducer removes the closed gzip.
    assert_waiting()
    current = source_dir / "1790000"
    current.mkdir()
    assert_waiting()
    book = current / "book.jsonl.gz"
    book.touch()
    os.utime(book, (1795, 1795))
    row = source_row()
    assert row["state"] == "работает"
    assert row["last"] == status.local(1795)


def test_long_rotation_is_stale_and_preserves_worker_error(source_dir):
    folder = source_dir / "1100000"
    folder.mkdir()
    (folder / "done.json").write_text('{"end":1700000,"errors":[]}')
    row = source_row()
    assert row["state"] == "данные устарели"
    assert row["last"] == status.local(1700)

    (source_dir / "worker-status.json").write_text('{"state":"error"}')
    assert source_row()["state"] == "ошибка источника"
