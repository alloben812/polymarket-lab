import time

from latency.run import DATA, write_json

LATEST = DATA / "book_gate/latest.json"


def update(state, slug, hour, pid=None, **fields):
    LATEST.parent.mkdir(parents=True, exist_ok=True)
    write_json(
        LATEST,
        dict(
            state=state,
            slug=slug,
            hour=hour,
            pid=pid,
            checked_ms=time.time_ns() // 1_000_000,
            coverage="single_market",
            **fields,
        ),
    )
