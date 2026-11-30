"""Compare the committed release-day rows to Gamma's individual market definitions."""
import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path


def compare_event(stored):
    url = "https://gamma-api.polymarket.com/events/slug/" + urllib.parse.quote(stored["slug"], safe="")
    req = urllib.request.Request(url, headers={"User-Agent": "polymarket-lab/1.0"})
    with urllib.request.urlopen(req, timeout=10) as response:
        current = json.load(response)
    errors = []
    rows = {str(m["id"]): m for m in current["markets"]}
    listed = set()
    seen_tokens = set()
    for market in stored["markets"]:
        mid = str(market["market_id"])
        raw = rows.get(mid)
        if raw is None or mid in listed:
            errors.append(f"{mid}: absent or duplicated market")
            continue
        listed.add(mid)
        labels = json.loads(raw["outcomes"])
        tokens = dict(zip(labels, json.loads(raw["clobTokenIds"]), strict=True))
        for field, left, right in [
            ("slug", market["slug"], raw["slug"]),
            ("question", market["question"], raw["question"]),
            ("rules", market["description"], raw["description"]),
            ("condition", market.get("condition_id", market.get("conditionId")), raw["conditionId"]),
            ("YES", market["yes_token"], tokens.get("Yes")),
            ("NO", market["no_token"], tokens.get("No")),
        ]:
            if left is None or left != right:
                errors.append(f"{mid}: different {field}")
        for token in tokens.values():
            if token in seen_tokens:
                errors.append(f"{mid}: reused token")
            seen_tokens.add(token)
    for mid, raw in rows.items():
        if not raw["closed"] and raw["acceptingOrders"] and mid not in listed:
            errors.append(f"{mid}: open market missing")
    return len(listed), errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("maps", nargs="+", type=Path)
    ok = True
    for path in parser.parse_args().maps:
        mapping = json.loads(path.read_text())
        for event in mapping["events"]:
            count, errors = compare_event(event)
            print(f"{event['slug']}: {count} markets; {len(errors)} differences")
            for error in errors:
                print(error)
            ok = ok and not errors
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
