from types import SimpleNamespace
from unittest.mock import patch

import pytest

from latency.forward_paper import service
from latency.forward_paper.rules import RuleGate


def test_release_priority_stops_network_before_the_request():
    t = service.PROTECTED[0][0]
    with (
        patch.object(service.time, "time", return_value=t),
        patch.object(service, "build_opener") as opener,
    ):
        with pytest.raises(RuntimeError):
            service.guarded_request("https://clob.polymarket.com/books", [])
        opener.assert_not_called()


def test_same_millisecond_change_or_missing_watermark_is_censored():
    receiver = SimpleNamespace(
        books=SimpleNamespace(confirmed=12), gaps={}, books_at=lambda m, t: {"price": t}
    )
    assert service.Run.covered_books_at(receiver, {}, 11) is None
    receiver.books_at = lambda m, t: {"price": 1}
    assert service.Run.covered_books_at(receiver, {}, 11) == {"price": 1}
    assert service.Run.covered_books_at(receiver, {}, 12) is None


def test_registration_absent_and_preregistration_cannot_assign_day_zero(tmp_path):
    gate = RuleGate(tmp_path, lambda *args, **kwargs: None)
    assert gate.dates(1) == {}
    receiver = SimpleNamespace(rule_gate=gate)
    assert service.Run.staged(receiver, {"lead": 1}, 1)["study_period"] == "preliminary"
