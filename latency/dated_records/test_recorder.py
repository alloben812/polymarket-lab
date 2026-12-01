import json

import pytest

from .recorder import Depth, Ledger, Segment, Universe, catalog, entries, replay


def market():
    return dict(
        condition_id="0x" + "a" * 64,
        study="RND2-04",
        event_slug="precipitation-in-london-in-november",
        slug="will-london-have-between-75-100mm-of-precipitation-in-november",
        family="precip_london",
        tokens=["10", "11"],
        outcomes=["Yes", "No"],
        recordable=True,
    )


def universe(path):
    path.write_text(json.dumps(dict(schema_version=1, markets=[market()])))
    return Universe(catalog(path))


def write_slot(home, u, start, frames, end, confirmed, why="disconnect", cache=None):
    ledger = cache or Ledger(u)
    tape = Segment(home, start, start + 100, ledger, start, 0)
    for wall, events in frames:
        tape.add(["frame", wall, wall + 100, events])
        ledger.ingest(wall, events)
    tape.close(end, end + 100, confirmed, why)
    return ledger


def test_actual_london_best_levels_mirror_and_conditional_size_control(tmp_path):
    # Public initial message at 00:21:19.337411 UTC for the 75–100 mm bucket.
    u = universe(tmp_path / "catalog.json")
    cid = market()["condition_id"]
    t = 1796084479337411000
    venue = "1796084460525"
    book = dict(event_type="book", market=cid, timestamp=venue)

    def top(p, z):
        return [{"price": p, "size": z}]

    rows = u.compact(
        [
            dict(
                book,
                asset_id="10",
                bids=top(".001", "155.99"),
                asks=top(".007", "45.30"),
            ),
            dict(
                book,
                asset_id="11",
                bids=top(".993", "45.30"),
                asks=top(".999", "155.99"),
            ),
        ]
    )
    cash = dict(
        event_type="last_trade_price",
        market=cid,
        asset_id="11",
        timestamp=venue,
        side="BUY",
        price=".993",
        size="3",
        trader="private",
        transaction_hash="0x" + "3" * 64,
    )
    d = u.compact(
        {
            "event_type": "price_change",
            "market": cid,
            "timestamp": str(int(venue) + 1),
            "price_changes": [
                dict(asset_id="10", side="SELL", price=".007", size="0"),
                dict(
                    asset_id="10",
                    side="SELL",
                    price=".008",
                    size="8",
                    best_bid=".001",
                    best_ask=".008",
                ),
            ],
        }
    )
    trades = u.compact([cash, cash])
    assert len(trades) == 2 and all(
        row[0] == "t" and row[1] == 1 and len(row[-1]["transaction_hash"]) == 64
        for row in trades
    )
    assert "private" not in str(trades) and cash["transaction_hash"] not in str(trades)
    ledger = write_slot(
        tmp_path, u, t - 2, [(t, rows), (t + 10, d), (t + 11, trades)], t + 16, t + 11
    )
    yes, no = (replay(tmp_path, x, t) for x in u.ids)
    assert yes["bids"] == [["0.001", "155.99"]] and yes["asks"] == [["0.007", "45.3"]]
    control = no["direct_mirror_top"]
    assert (
        control["same_receive_time"]
        and control["same_venue_time"]
        and control["matches_derived_top_and_sizes"]
    )
    assert (
        no["bids"] == [["0.993", "45.3"]] and no["depth_source"] == "mirrored_canonical"
    )
    moved = replay(tmp_path, "11", t + 10)
    assert (
        moved["bids"] == [["0.992", "8"]]
        and not moved["direct_mirror_top"]["same_receive_time"]
    )
    assert moved["direct_mirror_top"]["matches_derived_top_and_sizes"] is False
    assert replay(tmp_path, "11", t + 13)["state"] == "unknown"
    fresh = write_slot(tmp_path, u, t + 20, [(t + 21, d)], t + 23, t + 21)
    assert (
        not fresh.depths[0].sides
        and replay(tmp_path, "10", t + 21)["reason"] == "no_valid_depth_snapshot"
    )
    write_slot(tmp_path, u, t + 30, [(t + 31, rows)], t + 40, t + 31)
    assert replay(tmp_path, "10", t + 31)["state"] == "observed"
    assert ledger.counts["RND2-04"]["t"] == 2


def test_carry_checkpoint_and_no_future_depth_cross_gap(tmp_path):
    u = universe(tmp_path / "catalog.json")
    a = [["s", 0, 10, [["0.4", "20"]], [["0.7", "22"]]]]
    ledger = write_slot(tmp_path, u, 100, [(101, a)], 110, 110, "rotate")
    assert replay(tmp_path, "10", 108)["state"] == "observed"
    write_slot(
        tmp_path,
        u,
        110,
        [(120, [["d", 0, 11, [["BUY", "0.4", "21", None, None]]]])],
        122,
        120,
        cache=ledger,
    )
    assert replay(tmp_path, "10", 115)["bids"] == [["0.4", "20"]]
    assert replay(tmp_path, "10", 120)["bids"] == [["0.4", "21"]]
    assert replay(tmp_path, "10", 123)["state"] == "unknown"
    assert len(list((tmp_path / "universes").glob("*"))) == 1


def test_torn_frame_is_ignored_only_for_open_or_interrupted_tape(tmp_path):
    u = universe(tmp_path / "catalog.json")
    s = Segment(tmp_path, 100, 100, Ledger(u), 1, None)
    s.add(["frame", 110, 110, [["s", 0, 10, [], []]]])
    s.flush()
    s.add(["heartbeat", 120, 120, None])
    s.close(125, 125, 120, "normal")
    path = s.path.with_suffix("")
    path.write_bytes(path.read_bytes()[:-4])
    with pytest.raises(ValueError, match="truncated"):
        list(entries(path))
    interrupted = path.with_suffix(".zst.partial")
    path.rename(interrupted)
    assert [r[0] for r in entries(interrupted)] == ["header", "frame"]
    assert replay(tmp_path, "10", 120)["state"] == "unknown"


def test_catalog_filter_and_unordered_invalidation(tmp_path):
    path = tmp_path / "catalog.json"
    m = market()
    path.write_text(
        json.dumps(
            dict(
                schema_version=1,
                markets=[m | {"recordable": False}, m | {"outcomes": ["No", "Yes"]}],
            )
        )
    )
    assert catalog(path)[0]["canonical"] == 1
    path.write_text(json.dumps(dict(schema_version=1, markets=[m, m])))
    with pytest.raises(ValueError, match="identity"):
        catalog(path)
    d = Depth()
    d.apply(["s", 1, 3, [["0.1", "5"]], []], 10)
    d.apply(["d", 1, 2, []], 12)
    assert d.levels() is None


def test_columnar_stream_restores_exact_clocks_empty_frames_and_trade_order():
    from .recorder import pack_block, unpack_block

    rows = [
        ["heartbeat", 1, 11, None],
        ["frame", 1, 12, []],
        [
            "frame",
            1999977,
            2002001,
            [
                ["t", 5, 241, "BUY", "0.2", None, None, {}],
                ["d", 3, None, [["SELL", "0.9", "0", None, None]]],
                ["t", 9, 241, "SELL", "0.8", "3", None, {}],
            ],
        ],
        ["end", 2400000, 2410000, {"confirmed_ns": 1999977}],
    ]
    assert list(unpack_block(json.loads(json.dumps(pack_block(rows))))) == rows
    assert list(unpack_block(pack_block(rows[:1]))) == rows[:1]


def test_offline_budget_projection_promotes_boundary_levels_and_keeps_both_outcomes(
    tmp_path,
):
    from .recorder_budget import Projection

    u = universe(tmp_path / "catalog.json")
    market_a = u.markets[0] | {"study": "RND2-02"}
    p = Projection([market_a])
    p.header({"checkpoints": []})
    seed = [
        "s",
        0,
        1,
        [["0.2", "63"], ["0.12", "200"]],
        [["0.25", "200"], ["0.50", "300"], ["0.97", "200"]],
    ]
    first = p.event(seed, 100)
    assert (
        first[0] == "l"
        and first[3] == [["0.2", "63"]]
        and first[4] == [["0.25", "200"]]
    )
    assert p.event(["d", 0, 2, [["SELL", "0.97", "300", None, None]]], 110) is None
    changed = p.event(
        [
            "d",
            0,
            3,
            [["SELL", "0.25", "0", None, None], ["BUY", "0.2", "0", None, None]],
        ],
        120,
    )
    assert [1, "0.50", "300"] in changed[3]
    assert [0, "0.12", "200"] in changed[3]
    assert p.event(["d", 0, 1, []], 130) == ["u", 0, 1]
    msg = ["t", 1, None, "BUY", "0.2", None, None, {}]
    assert p.event(msg, 131) == msg


def test_space_benchmark_one_pass_keeps_all_source_bytes(tmp_path):
    from .recorder_benchmark import measure
    from .recorder import raw
    import zstandard

    u = universe(tmp_path / "catalog.json")
    h = dict(markets=u.markets, market_sha256=u.digest, checkpoints=[])
    rows = [
        ["header", 1000, 2000, h],
        ["frame", 1010, 2010, [["s", 0, 10, [], []]]],
        ["heartbeat", 1100, 2100, None],
        ["end", 1200, 2200, {"confirmed_ns": 1100}],
    ]
    path = tmp_path / "legacy.zst"
    path.write_bytes(
        zstandard.ZstdCompressor(write_checksum=True).compress(
            b"".join(raw(r) + b"\n" for r in rows)
        )
    )
    result = measure(path)
    assert result["old_uncompressed_sha256"] == result["restored_uncompressed_sha256"]
    assert (
        result["records"] == 4
        and result["annual_cap_verification"]["unchanged_precip_events"] == 1
    )
