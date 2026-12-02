"""Compare the frozen football strategy on sealed prefixes of 60, 66 and 67 hours."""

import json

from .hours_21_23 import audit
from .hours_50_58 import PREFIX58
from .hours_59_60 import PREFIX60, hour_details

PREFIX66 = "96cb251d737d7af3dee8ea75e2dc6f369d0412ead8b3b71b5725e837c1744745"
PREFIX67 = "a729ff31df1640b0e88484498c1d481af24fd01d558b12c056fbf65afd3a5181"


def report():
    checkpoints = {}
    added_hours = []
    for previous, before, through, after in (
        (58, PREFIX58, 60, PREFIX60),
        (60, PREFIX60, 66, PREFIX66),
        (66, PREFIX66, 67, PREFIX67),
    ):
        result = audit(
            previous=previous, previous_sha=before, through=through, through_sha=after
        )
        primary = result["primary"]
        checkpoints[through] = dict(
            prefix_sha256=result["prefix_sha256"],
            out_of_sample=primary["out_of_sample"]["cumulative"],
            in_sample_diagnostic=primary["original_sample"]["cumulative"],
            decision=result["coverage"]["decision"],
            without_previously_read_hours=result["without_known_prior_reads"],
            original_sample_hours_missing=result["original_sample_hours_missing"],
        )
        if through > 60:
            for receipt in result["receipts"]:
                added_hours.append({**receipt, **hour_details(receipt)})
    return dict(checkpoints=checkpoints, hours_after_60=added_hours)


if __name__ == "__main__":
    print(json.dumps(report(), ensure_ascii=False, indent=2, sort_keys=True))
