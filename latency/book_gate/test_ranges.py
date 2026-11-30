from decimal import Decimal
from io import BytesIO

import pytest

pa = pytest.importorskip("pyarrow")
import pyarrow.parquet as pq  # noqa: E402
from latency.book_gate import one_market  # noqa: E402


def test_original_parquet_offsets_are_preserved_with_a_range_source():
    out = BytesIO()
    pq.write_table(
        pa.table({"market": [b"a", b"b", b"a", b"c"], "price": [Decimal(".2")] * 4}),
        out,
        row_group_size=2,
    )
    body = out.getvalue()

    class MemoryRanges:
        calls = []

        def fetch(self, url, limit, byte_range):
            start, end, size = byte_range
            assert size == len(body) and limit == end - start + 1
            self.calls.append((start, end))
            return body[start : end + 1]

    fake = MemoryRanges()
    r = one_market.Remote(fake, "unused", len(body))
    assert r.group(1, ["market"]).to_pydict() == {"market": [b"a", b"c"]}
    assert r.group(0, ["market", "price"]).num_rows == 2
    assert all((end - start + 1) < len(body) for start, end in fake.calls)
    assert not one_market.might(r.limits(0)["market"], b"c")
    assert one_market.might(r.limits(0)["market"], None)
