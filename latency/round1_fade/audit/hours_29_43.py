"""Reproduce the football checkpoint at 43 hours and separate the two samples in active hours."""

from hashlib import sha256
import json

from ..report import DATA
from .hours_21_23 import audit, primary


def report():
    result = audit(
        previous=28,
        previous_sha="98750d238057b32aeefeb50ad74aaf3c48608d8c5cd309f0fd089606bc483479",
        through=43,
        through_sha="2ee9662af17c33ba4174e50b8c402e8cb48723881e2f0d9ab6f14aea60355061",
    )
    active_hours = []
    for receipt in result["receipts"]:
        if not any(receipt["scenario_rows"]):
            continue
        raw = (DATA / "round1_fade/hours" / (receipt["hour"] + ".json")).read_bytes()
        if sha256(raw).hexdigest() != receipt["sha256"]:
            raise ValueError("Active-hour receipt changed during review")
        hour = json.loads(raw)
        detail = dict(position=receipt["position"], hour=hour["hour"])
        for sample, field in (("out_of_sample", ""), ("original_sample", "in_sample_")):
            metrics, matches = primary([hour], field)
            detail[sample] = {**metrics, "filled_match_ids": sorted(matches)}
        active_hours.append(detail)
    result["new_active_hours"] = active_hours
    return result


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, ensure_ascii=False))
