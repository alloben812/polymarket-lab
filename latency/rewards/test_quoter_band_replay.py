import pytest

from .quoter_account import report
from .quoter_band_replay import replay
from .quoter_engine import initial_state
from .quoter_store import database, pack, unpack
from .test_quoter_report import T, ev, minute, priced, row


def test_replay_verifies_receipts_and_keeps_unknown_books(tmp_path):
    db = database(tmp_path / "paper.sqlite")
    state = initial_state(200)
    minute(db, state, T, [ev("refresh", T, markets=[row()]), priced(T)])
    minute(
        db,
        state,
        T + 1,
        [ev("refresh", T + 1, markets=[row()]), ev("sample", T + 1, 30000, cid="a")],
    )
    with pytest.raises(ValueError, match="incomplete"):
        replay(db, T, 3)
    verified = replay(db, T, 2)
    for m in verified["models"].values():
        assert (m["both_in"], m["unknown_pair"], m["any_in"]) == (1, 1, 1)
    detail = report(db, T, T + 2, campaign_start=T)["period_detail"]
    assert detail["band_replay"]["verified_minutes"] == 2
    assert detail["models"]["P"]["band_at_sample"] == verified["models"]["P"]
    audit = unpack(
        db.execute("SELECT audit FROM accounted WHERE minute=?", (T,)).fetchone()[0]
    )
    audit["summary"]["P"]["free_usd"] += 0.25
    db.execute("UPDATE accounted SET audit=? WHERE minute=?", (pack(audit), T))
    with pytest.raises(ValueError, match="archived account summary differs"):
        replay(db, T, 2)
    records = unpack(
        db.execute("SELECT records FROM accounted WHERE minute=?", (T,)).fetchone()[0]
    )
    records[-1]["reward_usd"] = 123
    db.execute("UPDATE accounted SET records=? WHERE minute=?", (pack(records), T))
    with pytest.raises(ValueError, match="original records differ"):
        replay(db, T, 2)


def test_controls_report_uses_the_common_universe_in_its_own_window(tmp_path):
    base = database(tmp_path / "base.sqlite")
    control = database(tmp_path / "control.sqlite")
    for tick in (T, T + 1):
        base.execute("INSERT INTO transitions VALUES (?, 'x', 'rate', 10, 11)", (tick,))
    source = report(
        control, T + 1, T + 2, campaign_start=T + 1, variant="B", universe_db=base
    )
    data = source["period_detail"]
    assert source["universe"] == data["universe"]
    assert data["universe"]["changes"] == {"rate": {"changes": 1, "markets": 1}}
    assert data["accounted_minutes"] == 0 and "band_replay" not in data
