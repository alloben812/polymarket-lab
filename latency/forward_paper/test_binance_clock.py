from contextlib import nullcontext
from types import SimpleNamespace

from latency.forward_paper import binance_clock as clock


def test_exchange_time_sample_excludes_connect_and_preserves_the_http_bracket(
    monkeypatch,
):
    ns = 1_000_000_000

    def later(ms):
        nonlocal ns
        ns += ms * 1_000_000

    monkeypatch.setattr(clock.time, "time_ns", lambda: ns)
    monkeypatch.setattr(clock.time, "monotonic_ns", lambda: ns)

    class Connection:
        def connect(self):
            later(900)

        def request(self, method, path, headers):
            assert (
                self.auto_open is False and method == "GET" and path == "/api/v3/time"
            )
            later(21)

        def getresponse(self):
            later(10)
            return nullcontext(
                SimpleNamespace(
                    status=200,
                    read=lambda n: b'{"serverTime":1925}',
                    getheader=lambda k, d: d,
                )
            )

        def close(self):
            later(170)

    monkeypatch.setattr(clock, "HTTPSConnection", lambda host, timeout: Connection())
    x = clock.sample()
    assert (x["from_ms"], x["until_ms"], x["server_ms"]) == (1900, 1931, 1925)
    assert x["transport"] == clock.TRANSPORT


def group(base, offset):
    # The last response is fastest. All the others have a deliberately bad midpoint.
    return [
        {
            "transport": clock.TRANSPORT,
            "from_ms": base - 60,
            "until_ms": base - 40,
            "server_ms": base + 200,
        }
    ] * 4 + [
        {
            "transport": clock.TRANSPORT,
            "from_ms": base - 20,
            "until_ms": base - 10,
            "server_ms": base - 15 - offset,
        }
    ]


def test_batch_and_restart_keep_only_fresh_calibrations_from_timed_http(tmp_path):
    path = tmp_path / "clock.json"
    path.write_text('{"transport":"tls_included","points":[[100,80,90,800]]}')
    c = clock.Calibration(path, 100)
    assert c.at(100) is None
    assert c.record(group(1000, 10)[:4], 1000) is None
    old = group(1000, 10)
    old[-1]["transport"] = "tls_included"
    assert c.record(old, 1000) is None
    for t, offset in [(1000, 10), (2000, 30)]:
        c.record(group(t, offset), t)
    assert c.at(2100) == (2000, 20)
    c = clock.Calibration(path, 2500)
    assert c.at(2500) == (2000, 20)
    assert c.at(1001 + clock.FOUR_HOURS) == (2000, 30)
    assert c.at(2001 + clock.FOUR_HOURS) is None


def test_damaged_clock_history_resumes_observation_without_offset(tmp_path):
    path = tmp_path / "clock.json"
    path.write_text("{")
    c = clock.Calibration(path, 1000)
    assert c.at(1000) is None and c.restore_error == "JSONDecodeError"
    c.record(group(1000, 12), 1000)
    assert clock.Calibration(path, 1001).at(1001) == (1000, 12)


def test_close_diagnostic_has_explicit_cutoff_and_uses_exchange_trade_order():
    from latency.forward_paper.clock_audit import compare

    rows = [
        {"type": "second", "ts_ms": 1990, "t_d": 1990, "s": 1, "close": 10},
        {"type": "binance", "ts_ms": 1970, "data": {"t": 2, "T": 1950, "p": "10"}},
        {"type": "binance", "ts_ms": 2090, "data": {"t": 3, "T": 1992, "p": "11"}},
        {"type": "binance_late", "ts_ms": 2090},
        {"type": "binance", "ts_ms": 4100, "data": {"t": 4, "T": 1999, "p": "10"}},
    ]
    r = compare(rows, 1000, 2000)
    assert (
        r["different_final_trade_close"]
        == r["different_and_final_trade_received_by_local_grace"]
        == 1
    )
    assert r["received_trades"] == 1 and r["late"] == 0
    assert r["median_close_local_ms_after_second_end"] == -10


def test_clock_audit_validates_sealed_mixed_codec_tail_after_watermark(tmp_path):
    import gzip
    import pytest
    import zstandard

    from latency.forward_paper.clock_audit import rows_near

    (tmp_path / "1.123.jsonl.gz").write_bytes(gzip.compress(b'{"type":"tick"}\n'))
    tail = tmp_path / "2.123.jsonl.zst"
    complete = zstandard.compress(b'{"type":"binance","ts_ms":123000}\n')
    tail.write_bytes(complete)
    assert list(rows_near(tmp_path, 60000, 120000)) == [{"type": "tick"}]
    tail.write_bytes(complete + zstandard.compress(b'{"type":"tick"}\n')[:-1])
    with pytest.raises(EOFError):
        list(rows_near(tmp_path, 60000, 120000))
