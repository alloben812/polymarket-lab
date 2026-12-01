"""Compare sealed football hours 24 and 25 with the published first 23."""

import json

from .hours_21_23 import FINAL_PREFIX, audit


if __name__ == "__main__":
    result = audit(
        previous=23,
        previous_sha=FINAL_PREFIX,
        through=25,
        through_sha="80fd8d2cb8029215ae9f9cdfa778362dfc49faafce479461667d5806c9c5e119",
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
