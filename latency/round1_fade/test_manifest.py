from hashlib import sha1, sha256
import json

import pytest

from . import source

pytest.importorskip("pyarrow")

HOUR = "2026-10-27T12"
LOC = "2026-10-27/12"
NAME = HOUR + ".manifest.json"


class ManifestWire:
    def __init__(self, size):
        self.opening = {
            "role": "opening_state",
            "file": "opening.parquet",
            "sha256": "a" * 64,
        }
        self.sports = {
            "role": "lean",
            "category": "sports",
            "file": "sports.parquet",
            "sha256": "b" * 64,
        }
        cfb = {**self.sports, "file": "sports.cfb.parquet"}
        doc = dict(
            hour=LOC,
            layout_check="PASS",
            sub_tag_rows={},
            files=[cfb, self.opening, self.sports],
        )
        self.raw = json.dumps(doc).encode().ljust(size)
        self.oid = sha1(f"blob {size}\0".encode() + self.raw).hexdigest()
        self.calls = []
        self.status = {}
        self.stop_second_range = False

    def update(self, **fields):
        self.status.update(fields)

    def get(self, url, limit, span=None):
        self.calls.append((url, limit, span))
        assert self.status == dict(
            stage="reading_manifest", source_hour=HOUR, file=NAME
        )
        assert source.REVISION in url and 0 < limit <= 4_000_000
        if "/tree/" in url:
            assert url.endswith(f"/v3.1/{LOC}?limit=1000")
            return json.dumps(
                [
                    dict(
                        type="file",
                        path=f"v3.1/{LOC}/{NAME}",
                        size=len(self.raw),
                        oid=self.oid,
                    )
                ]
            ).encode()
        assert url == f"{source.ARCHIVE}/{LOC}/{NAME}"
        if span is None:
            assert limit == len(self.raw)
            return self.raw
        start, end, size = span
        assert end - start + 1 == limit and size == len(self.raw)
        if start and self.stop_second_range:
            raise source.Pause("protected_macro_window")
        return self.raw[start : end + 1]


@pytest.mark.parametrize("size", [1000, 6_384_355])
def test_pinned_manifest_preserves_historical_proof_and_uses_bounded_wire(
    tmp_path, size
):
    wire = ManifestWire(size)
    expected = dict(
        hour=HOUR,
        archive_revision=source.REVISION,
        manifest_sha256=sha256(wire.raw).hexdigest(),
        files=[wire.opening, wire.sports],
    )
    assert source.manifest(tmp_path, wire, HOUR) == expected
    ranges = [call[2] for call in wire.calls]
    assert ranges == (
        [None, None]
        if size == 1000
        else [None, (0, 3_999_999, size), (4_000_000, size - 1, size)]
    )
    cached = tmp_path / "manifests" / (HOUR + ".json")
    assert json.loads(cached.read_bytes()) == expected
    # Legacy checkpoints use the same fields. Cache hits do not contact the source.
    assert source.manifest(tmp_path, None, HOUR) == expected


def test_interrupted_or_unverified_manifest_never_creates_checkpoint(tmp_path):
    wire = ManifestWire(6_384_355)
    wire.stop_second_range = True
    with pytest.raises(source.Pause, match="protected_macro_window"):
        source.manifest(tmp_path, wire, HOUR)
    assert wire.status == dict(stage="reading_manifest", source_hour=HOUR, file=NAME)
    cached = tmp_path / "manifests" / (HOUR + ".json")
    assert not cached.exists()
    wire.stop_second_range = False
    wire.oid = "0" * 40
    with pytest.raises(ValueError, match="differs from pinned Git object"):
        source.manifest(tmp_path, wire, HOUR)
    assert not cached.exists()
