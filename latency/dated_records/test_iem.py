from hashlib import sha256
import json
from urllib.parse import urlencode
import pytest
from . import iem, iem_http


def text(pil="CLINYC", month="NOVEMBER", cum="T", extra=""):
    station = iem.STATIONS[pil[-3:]][1]
    return f"""123
CDUS41 {iem.STATIONS[pil[-3:]][0]} 302154
{pil}
{extra}
...THE {station} CLIMATE SUMMARY FOR {month} 30 2026...
PRECIPITATION (IN)
 TODAY              0.02
 MONTH TO DATE      {cum}    4.00

SNOWFALL (IN)
 MONTH TO DATE      123.00
"""


def row(raw, pil="CLINYC", issued="2026-11-30T21:54Z"):
    return dict(
        data=raw, cccc=iem.STATIONS[pil[-3:]][0], ttaaii="CDUS41", utcvalid=issued
    )


def poll(r, rows, t, pil="CLINYC", lo="2026-11-27T00:00Z"):
    raw = json.dumps({"results": rows, "generated_at": iem.utc(t - 0.4)}).encode()
    path = "/json/nwstext_search.py?" + urlencode(
        dict(awipsid=pil, sts=lo, ets=iem.END)
    )
    n = dict(sent=t, received=t + 1, sha256=sha256(raw).hexdigest(), status=200)
    iem.ingest(r, pil, path, n, raw)


def test_report_value_and_station_binding():
    v = iem.parse_row("CLINYC", row(text()))
    assert (
        v["november"]
        and v["station_checked"]
        and v["precip_inches"] == "T"
        and v["value_status"] == "trace"
    )
    assert (
        v["decision_protocol_utc"] == "2026-11-30T22:04:00.000Z"
        and not v["official_finalization_confirmed"]
    )
    for s in ("SEW", "SEA"):
        p = "CLI" + s
        v = iem.parse_row(p, row(text(p, cum="MM"), p))
        assert (
            v["value_status"] == "missing"
            and v["station_checked"]
            and not v["official_finalization_confirmed"]
        )
    v = iem.parse_row("CLINYC", row(text(month="OCTOBER")))
    assert not v["november"]
    m = (
        text("CLMSEW")
        .replace("NOVEMBER 30 2026", "THE MONTH OF NOVEMBER 2026")
        .replace("MONTH TO DATE", "TOTALS")
    )
    assert iem.parse_row("CLMSEW", row(m, "CLMSEW"))["november"]
    cf = "CDUS41 KSEW 302154\nCF6SEW\n      STATION:   SEATTLE WA WFO\n         MONTH: NOVEMBER\n YEAR:  2026\nAVERAGE MONTHLY: 43   TOTAL FOR MONTH: 4.80  1 = FOG"
    v = iem.parse_row("CF6SEW", row(cf, "CF6SEW"))
    assert v["november"] and v["station_checked"] and v["precip_inches"] == "4.80"
    with pytest.raises(ValueError):
        iem.parse_row("CLISEA", row(text()))


def test_absence_window_corrections_and_idempotent_first_seen(tmp_path):
    r = iem_http.Reader(tmp_path)
    iem.schema(r)
    t = iem.instant("2026-12-01T01:00Z")
    base = row(text(cum="5.70"))
    poll(r, [base], t)
    poll(r, [base], t + 20)
    poll(r, [base], t + 20)
    a = list(iem.product_rows(r))
    assert len(a) == 1 and a[0]["previous_poll_sent_utc"] is None
    assert a[0]["first_seen_utc"] == iem.utc(t + 1) and a[0][
        "first_poll_sent_utc"
    ] == iem.utc(t)
    corrected = row(text(cum="5.71", extra="CORRECTED"))
    poll(r, [base, corrected], t + 40)
    a = list(iem.product_rows(r))
    assert len(a) == 2 and a[1]["correction"]
    assert (
        a[1]["decision_protocol_utc"] == a[0]["decision_protocol_utc"]
        and a[1]["text_sha256"] != a[0]["text_sha256"]
    )
    assert a[1]["previous_poll_sent_utc"] == iem.utc(t + 20) and a[1][
        "last_negative_snapshot_utc"
    ] == iem.utc(t + 19.6)
    assert len(list((tmp_path / "products").glob("*.txt"))) == 2
    new = row(text(cum="6.10"), issued="2026-11-26T21:54Z")
    poll(r, [new], t + 60, lo="2026-11-01T00:00Z")
    assert list(iem.product_rows(r))[-1]["previous_poll_sent_utc"] is None
    assert iem.verify(tmp_path) == dict(
        verified_baseline_responses=0,
        polls=4,
        polls_with_membership=4,
        verified_first_texts=3,
        verified_previous_absences=1,
    )
    proof = next((tmp_path / "first-responses").glob("*.json.gz"))
    proof.write_bytes(b"bad")
    with pytest.raises((ValueError, OSError)):
        iem.verify(tmp_path)


def test_no_poll_when_robots_forbids_or_macro(tmp_path, monkeypatch):
    r = iem_http.Reader(tmp_path)
    f = tmp_path / "policy"
    f.mkdir()
    (f / "robots.txt").write_text("User-agent: *\nDisallow: /blocked\n")
    r.set_policy("terms_receipt", "test")
    monkeypatch.setattr(
        iem_http, "HTTPSConnection", lambda *_a, **_k: pytest.fail("no data call")
    )
    with pytest.raises(iem_http.Refused):
        r.read("/blocked")
    monkeypatch.setattr(iem_http, "exclusion_until", lambda *_a, **_k: 99)
    with pytest.raises(iem_http.Paused, match="macro"):
        r.read("/allowed")
    assert r.conn.execute("SELECT count(*) FROM requests").fetchone()[0] == 0


class Response:
    def __init__(self, code):
        self.status = code
        self.headers = {"Retry-After": "100"}

    def read(self, _):
        return b"content"

    def getheader(self, key):
        return self.headers.get(key)


class Conn:
    def __init__(self, code):
        self.code = code

    def request(self, method, url, headers):
        assert method == "GET" and headers["User-Agent"] == "research-probe/1.0"

    def getresponse(self):
        return Response(self.code)

    def close(self):
        pass


@pytest.mark.parametrize("code,exc", [(403, iem_http.Refused), (429, iem_http.Paused)])
def test_403_or_429_stops_other_paths_and_survives_restart(
    tmp_path, monkeypatch, code, exc
):
    r = iem_http.Reader(tmp_path)
    monkeypatch.setattr(iem_http, "HTTPSConnection", lambda *a, **kw: Conn(code))
    monkeypatch.setattr(iem_http, "exclusion_until", lambda *a, **kw: 0)
    with pytest.raises(exc):
        r.read("/robots.txt", policy=True)
    r.conn.close()
    r = iem_http.Reader(tmp_path)
    monkeypatch.setattr(
        iem_http,
        "HTTPSConnection",
        lambda *_a, **_k: pytest.fail("must not contact again"),
    )
    if code == 403:
        with pytest.raises(exc):
            r.read("/other", policy=True)
    else:
        with pytest.raises(exc, match="backoff"):
            r.read("/robots.txt", policy=True)
    assert r.conn.execute("SELECT status FROM requests").fetchall() == [(code,)]


def test_disclaimer_change_requires_review_without_downloading_data(
    tmp_path, monkeypatch
):
    r = iem_http.Reader(tmp_path)
    monkeypatch.setattr(
        iem, "policy_file", lambda *_a: b"<p>Automated access is disallowed.</p>"
    )
    with pytest.raises(iem_http.Refused, match="terms changed"):
        iem.verify_policy(r)
    assert not r.policy("terms_receipt")


def test_continue_only_missing_november_monthly_after_initial_window():
    assert iem.watch_plan(iem.END_SECONDS - 1, set()) == {
        p: iem.freq(p) for p in iem.PILS
    }
    assert iem.watch_plan(iem.END_SECONDS, {"CLMNYC"}) == {
        "CLMSEW": 3600,
        "CLMSEA": 3600,
    }
    assert iem.watch_plan(iem.END_SECONDS, {"CLMNYC", "CLMSEW", "CLMSEA"}) == {}
    assert iem.watch_plan(iem.FINAL_SECONDS, set()) == {}


def test_incomplete_http_body_records_gap_instead_of_ingesting(tmp_path, monkeypatch):
    from http.client import IncompleteRead

    conn = Conn(200)
    rsp = Response(200)

    def failed(limit):
        raise IncompleteRead(b"early")

    rsp.read = failed
    conn.getresponse = lambda: rsp
    monkeypatch.setattr(iem_http, "HTTPSConnection", lambda *a, **kw: conn)
    monkeypatch.setattr(iem_http, "exclusion_until", lambda *a, **kw: 0)
    r = iem_http.Reader(tmp_path)
    with pytest.raises(iem_http.Paused, match="http_incomplete"):
        r.read("/robots.txt", policy=True)
    assert r.conn.execute(
        "SELECT received IS NOT NULL,status,sha FROM requests"
    ).fetchall() == [(1, 200, None)]


def test_enforces_shared_folder_cap_before_http(tmp_path, monkeypatch):
    monkeypatch.setattr(iem_http, "ROOT", tmp_path)
    monkeypatch.setattr(iem_http, "allocated_bytes", lambda p: 1_500_000_000)
    monkeypatch.setattr(iem_http, "exclusion_until", lambda *a, **kw: 0)
    monkeypatch.setattr(
        iem_http, "HTTPSConnection", lambda *a, **kw: pytest.fail("must not contact")
    )
    with pytest.raises(iem_http.Paused, match="research_disk_quota"):
        iem_http.Reader(tmp_path).read("/robots.txt", policy=True)
