"""Reproduce the new football purchases in frozen hours 26–28 against the first 25."""

from hashlib import sha256
import json

from ..report import DATA
from .hours_21_23 import audit


def report():
    result = audit(
        previous=25,
        previous_sha="80fd8d2cb8029215ae9f9cdfa778362dfc49faafce479461667d5806c9c5e119",
        through=28,
        through_sha="98750d238057b32aeefeb50ad74aaf3c48608d8c5cd309f0fd089606bc483479",
    )
    result["new_primary_fills"] = []
    for receipt in result["receipts"]:
        path = DATA / "round1_fade/hours" / (receipt["hour"] + ".json")
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != receipt["sha256"]:
            raise ValueError("Hour changed after verification")
        doc = json.loads(raw)
        for row in doc["events"]:
            if row["delay_s"] == 5 and row["stake_usd"] == 50 and row["filled"]:
                result["new_primary_fills"].append(dict(hour=receipt["hour"], **row))
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, ensure_ascii=False))
