import json

import pytest

from latency.book_gate import universe as u


def game(num=1, **kwargs):
    slug = "nhl-phi-wsh-2026-11-25"
    return dict(
        dict(
            conditionId=f"0x{num:064x}",
            id=str(num),
            slug=slug,
            sportsMarketType="moneyline",
            clobTokenIds='["123", "456"]',
            events=[{"slug": slug, "id": "10", "gameId": "30"}],
            createdAt="2026-10-02T00:00:00Z",
            gameStartTime="2026-11-20T00:00:00Z",
            closedTime="2026-11-30T00:00:00Z",
            secondsDelay=1,
            feeSchedule={"rate": 0.05},
        ),
        **kwargs,
    )


def test_delayed_start_and_actual_close_are_diagnostics_only(monkeypatch):
    raw = game(closedTime="2026-11-20T00:59:59Z")
    cid = raw["conditionId"]
    old = u.row(raw)
    assert not u.could_trade(old, u.HOURS[0])
    assert u.could_trade(u.row(game(gameStartTime="2026-12-09T01:00:00Z")), u.HOURS[0])

    monkeypatch.setattr(
        u,
        "archive_members",
        lambda h, r: ({bytes.fromhex(cid[2:])} if h == u.HOURS[0] else set(), {}),
    )
    monkeypatch.setattr(
        u, "pages", lambda r, p: [[raw]] if p["closed"] == "true" else [[]]
    )
    monkeypatch.setattr(u, "season_events", lambda r: ({cid: old}, {}))

    class Reader:
        def fetch(self, *args):
            return b'{"slug":"nhl","id":"899"}'

    data = u.collect(Reader())
    assert data["hours"][u.HOURS[0]] == [cid]
    assert data["evidence"][u.HOURS[0]]["outside_gamma_lifetime"] == [cid]
    assert data["hours"][u.HOURS[-1]] == []


def test_game_match_and_type_are_required():
    assert u.row(game(sportsMarketType="spreads")) is None
    assert u.row(game(slug="nhl-phi-wsh-2026-11-25-first-period")) is None
    assert u.row(game(sportsMarketType=None))["game_id"] == "30"
    with pytest.raises(ValueError, match="one game matching"):
        u.row(game(events=[]))
    with pytest.raises(ValueError, match="tokens"):
        u.row(game(clobTokenIds='["1","1"]'))


def test_pagination_rejects_repeated_cursor():
    class Reader:
        def fetch(self, *args):
            return json.dumps({"markets": [{}], "next_cursor": "repeated"}).encode()

    with pytest.raises(ValueError, match="pagination"):
        list(u.pages(Reader(), {}))


def test_wrong_generation_of_index_falls_back_to_all_lean_groups(tmp_path, monkeypatch):
    pa = pytest.importorskip("pyarrow")
    from types import SimpleNamespace
    from latency.book_gate import one_market

    hour = u.HOURS[0]
    name = hour + ".sports.parquet"
    manifest = tmp_path / "inputs.json"
    manifest.write_text(
        json.dumps(
            {
                "hours": [
                    dict(
                        hour=hour,
                        generation="a" * 64,
                        manifest_sha256="b" * 64,
                        files=[dict(file=name, size=300, role="lean", sha256="f" * 64)],
                    )
                ]
            }
        )
    )
    monkeypatch.setattr(one_market, "MANIFEST", manifest)
    idx = hour + ".x_market_index.aaaaaaaa.parquet"
    objects = [
        {"path": "v3.1/" + name, "size": 300, "lfs": {"oid": "f" * 64}},
        {"path": "v3.1/" + idx, "size": 200},
    ]

    class Reader:
        def fetch(self, *args):
            return json.dumps(objects).encode()

    conditions = [bytes.fromhex("0" + str(i)) * 32 for i in (1, 2)]
    looked_at = []

    class Remote:
        def __init__(self, reader, url, size):
            if url.endswith(idx):
                self.meta = SimpleNamespace(
                    metadata={b"manifest_sha256": json.dumps("wrong").encode()}
                )
            else:
                assert url.endswith(name)
                self.meta = SimpleNamespace(num_row_groups=2)

        def group(self, i, fields):
            assert fields == ["market"]
            looked_at.append(i)
            return pa.table({"market": [conditions[i], conditions[i]]})

    monkeypatch.setattr(one_market, "Remote", Remote)
    observed, evidence = u.archive_members(hour, Reader())
    assert observed == set(conditions) and looked_at == [0, 1]
    assert evidence == dict(
        method="pinned_lean_condition_column", groups=2, sports_conditions=2
    )
