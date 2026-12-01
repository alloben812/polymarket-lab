from datetime import datetime, UTC

from .annual_signals import HEADLINES, assemble, index
from .annual_windows import study_window, WINDOW
from .recorder import Ledger, Segment, S, Universe


def market(cid, slug, yes, no):
    return dict(
        condition_id=cid,
        event_slug=slug,
        study="RND2-02",
        family="time_poy",
        tokens=[yes, no],
        outcomes=["Yes", "No"],
        side_binding_valid=True,
        canonical=0,
        group_item_title=cid,
        closed=False,
        closed_winner=None,
        observed_ms=200_000_000,
        closed_time=None,
    )


HEAD = HEADLINES["time_poy"]
SIDE = "time-person-of-the-year-2026-which-theme"


def fixture(tmp):
    ms = [
        market("winner", HEAD, "1", "2"),
        market("other", HEAD, "3", "4"),
        market("side", SIDE, "5", "6"),
    ]
    cat = dict(
        markets=ms,
        events=[
            dict(slug=HEAD, market_count=2, family="time_poy"),
            dict(slug=SIDE, market_count=1, family="time_poy"),
        ],
    )
    return ms, cat


def tape(home, ms, start, events, end, session=None, why="stop"):
    u = Universe(ms)
    ledger = Ledger(u)
    t = Segment(home, start, start, ledger, session or start, None)
    t.add(["subscribe", start, start, list(range(len(u.ids)))])
    for wall, rows in events:
        t.add(["frame", wall, wall, rows])
        ledger.ingest(wall, rows)
    t.add(["heartbeat", end, end, None])
    t.close(end, end, end, why)


def trade(i, p, wall, side="BUY"):
    return ["t", i, wall // 10**6, side, p, "10", None]


def levels(i, wall):
    return ["s", i, wall // 10**6, [["0.2", "20"]], [["0.5", "30"]]]


def test_panel_only_reuses_unchanged_sealed_files(tmp_path, monkeypatch):
    from . import annual_signals

    ms, _ = fixture(tmp_path)
    s = 200_000 * S
    tape(tmp_path, ms, s, [(s, [trade(0, "0.95", s)])], s + 2 * S)
    path = next((tmp_path / "segments").glob("*.jsonl.zst"))
    calls = []
    real = annual_signals.digest

    def count(file):
        calls.append(file.name)
        return real(file)

    monkeypatch.setattr(annual_signals, "digest", count)
    cache = tmp_path / "index"
    first = index(tmp_path, cache, incremental=True)
    assert index(tmp_path, cache, incremental=True) == first
    assert calls == [path.name]
    other = path.with_suffix(".replacement")
    other.write_bytes(path.read_bytes())
    other.replace(path)
    assert index(tmp_path, cache, incremental=True) == first
    assert index(tmp_path, cache) == first
    assert len(calls) == 3


def test_normalized_print_including_sells_and_full_window_without_side_print(tmp_path):
    ms, cat = fixture(tmp_path)
    s = 200_000 * S
    tape(
        tmp_path,
        ms,
        s,
        [
            (s, [levels(4, s), trade(1, "0.98", s)]),
            (s + S, [trade(1, "0.1", s + S, "SELL")]),
            (s + 2 * S, [trade(0, "0.95", s + 2 * S)]),
        ],
        s + 602 * S,
    )
    scans = index(tmp_path, tmp_path / "idx")
    obs, settled, retro = assemble(cat, scans)
    assert len(obs) == 1 and not retro and settled["time_poy"]["binary_settled"] == 0
    signal = obs[0]["first_observed"]
    assert (
        signal["asset"],
        signal["outcome"],
        signal["side"],
        signal["yes_price"],
    ) == ("2", "no", "SELL", "0.9")
    assert (
        not obs[0]["first_recorded_trade_already_above"]
        and obs[0]["first_direct_yes"]["recv_ns"] == s + 2 * S
    )
    w, rows = study_window(tmp_path, scans, cat, signal)
    assert (
        w["source_gaps_ns"] == []
        and w["events"][SIDE]["full_600s_without_a_single_trade"] == 1
    )
    assert (
        rows[0]["full_canonical_ns"] == WINDOW
        and rows[0]["full_direct_no_depth_ns"] == 0
    )
    # This is a later Gamma release. Multiple actual YES winners may exist.
    for m in ms[:2]:
        m.update(
            closed=True,
            closed_winner="Yes",
            closed_time=datetime.fromtimestamp(s / S, UTC).isoformat(),
        )
    _, settled, retro = assemble(cat, scans)
    assert settled["time_poy"]["yes_winners"] == ["winner", "other"]
    assert retro[0]["first_observed_qualifying_in_protocol_window"] == signal
    assert (
        not retro[0]["comparable_to_single_winner_rule"]
        and retro[0]["missing_receive_intervals_ns"]
    )
    assert retro[1]["first_observed_qualifying_in_protocol_window"] is None


def test_gap_invalid_depth_and_instantaneous_no_control(tmp_path):
    ms, cat = fixture(tmp_path)
    s = 200_000 * S
    tape(
        tmp_path,
        ms,
        s,
        [
            (
                s,
                [
                    trade(0, "0.93", s),
                    levels(4, s),
                    ["m", 5, s // 10**6, ["0.5", "30"], ["0.8", "20"]],
                ],
            )
        ],
        s + 20 * S,
    )
    # Second session requires its own full snapshot. Its crossed book is unknown until replaced.
    tape(
        tmp_path,
        ms,
        s + 25 * S,
        [
            (
                s + 25 * S,
                [["d", 4, (s // 10**6) + 25000, [["BUY", "0.2", "3", None, None]]]],
            ),
            (
                s + 30 * S,
                [["s", 4, (s // 10**6) + 30000, [["0.9", "10"]], [["0.1", "3"]]]],
            ),
            (s + 40 * S, [levels(4, s + 40 * S)]),
        ],
        s + 602 * S,
    )
    scans = index(tmp_path, tmp_path / "idx")
    a = assemble(cat, scans)[0][0]["first_observed"]
    summary, rows = study_window(tmp_path, scans, cat, a)
    row = rows[0]
    assert summary["source_gaps_ns"] == [[s + 20 * S, s + 25 * S]]
    assert row["unknown_ns"] == 20 * S and row["full_canonical_ns"] == 580 * S
    assert row["simultaneous_top_match"] == 1 and row["direct_no_top_with_size"] == 1
    assert (
        row["side_trade_messages"] == 0
        and not summary["full_direct_no_depth_available"]
    )


def test_five_second_cell_uses_displayed_levels_before_future_update(tmp_path):
    ms, cat = fixture(tmp_path)
    s = 200_000 * S
    yes = ["s", 4, s // 10**6, [], [["0.5", "20"], ["0.8", "50"], ["0.96", "300"]]]
    removed = ["d", 4, s // 10**6 + 5001, [["SELL", "0.8", "0", None, None]]]
    tape(
        tmp_path,
        ms,
        s,
        [(s, [trade(0, "0.93", s), yes]), (s + 5 * S + 1000000, [removed])],
        s + 602 * S,
    )
    scans = index(tmp_path, tmp_path / "idx")
    anchor = assemble(cat, scans)[0][0]["first_observed"]
    w, rows = study_window(tmp_path, scans, cat, anchor)
    assert (
        rows[0]["at_five"]["displayed_usd"] == "50.0"
        and w["recorded_displayed_yes_at_5s"]["at_least_50"] == 1
    )
    assert rows[0]["at_five"]["best_ask"] == ["0.5", "20"]


def test_panel_distinguishes_observed_and_confirmed_and_rejects_older(tmp_path):
    import json
    from .annual_windows import publish_panel

    base = dict(
        sealed_through_ns=1000,
        catalog_observed_ms=10,
        settlement={"spotify_wrapped": {"yes_winners": []}},
        candidates=[],
        windows=[],
    )
    publish_panel(tmp_path, base)
    p = tmp_path / "annual-review.json"
    first = json.loads(p.read_text())
    assert first["last_candidate"] is None and first["last_candidate_full_600s"] is None
    signal = dict(family="spotify_wrapped", cid="c", recv_ns=900, yes_price="0.98")
    latest = dict(
        base,
        sealed_through_ns=2000,
        candidates=[dict(name="candidate", first_observed=signal)],
        windows=[dict(anchor=signal, events={"s": dict(full_600s=0, markets=30)})],
    )
    publish_panel(tmp_path, latest)
    publish_panel(tmp_path, base)
    row = json.loads(p.read_bytes())
    assert (
        row["windows_observed"] == 1
        and row["winner_tokens_confirmed"] == 0
        and row["last_candidate_full_600s"] == 0
    )
    assert (
        row["last_candidate"]["recv_ns"] == 900
        and row["last_candidate_side_markets"] == 30
    )
