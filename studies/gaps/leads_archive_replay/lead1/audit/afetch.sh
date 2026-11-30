#!/bin/bash
# Auditor's downloader (lead 1 audit). usage: afetch.sh <YYYY-MM-DDTHH> <raw_root>
# One file at a time: the hour listing, <tag>.opening_state.parquet and every <tag>.crypto*.parquet data file
# (no provenance / twin_check / verify_report). UA research-probe/1.0. 3 attempts; 429 -> 90 s; 403 final.
set -u
TAG=$1; ROOT=$2; DAY=${TAG:0:10}; HH=${TAG:11:2}; OUT=$ROOT/$TAG; mkdir -p "$OUT"
UA="research-probe/1.0"
API="https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/$DAY/$HH?limit=1000"
BASE="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH"
get() { # url out
  for a in 1 2 3; do
    code=$(curl -s -L -A "$UA" --max-time 900 -w '%{http_code}' -o "$2.part" "$1")
    if [ "$code" = "200" ] && [ -s "$2.part" ]; then mv "$2.part" "$2"; return 0; fi
    rm -f "$2.part"; echo "http $code $1 attempt $a" >&2
    [ "$code" = "403" ] && return 1
    [ "$code" = "404" ] && return 3
    if [ "$code" = "429" ]; then sleep 90; else sleep 10; fi
  done
  return 1
}
get "$API" "$OUT/list.json" || exit $?
for n in $(python3 -I -c "import json,sys; print('\n'.join(x['path'].rsplit('/',1)[-1] for x in json.load(open(sys.argv[1])) if isinstance(x,dict) and x.get('type')=='file'))" "$OUT/list.json"); do
  case "$n" in
    *provenance*|*twin*|*verify*) continue;;
    "$TAG.opening_state.parquet"|"$TAG".crypto*.parquet) get "$BASE/$n" "$OUT/$n" || exit 1;;
  esac
done
ls "$OUT"/*.opening_state.parquet >/dev/null 2>&1 && ls "$OUT"/*.crypto*.parquet >/dev/null 2>&1 || exit 1
exit 0
