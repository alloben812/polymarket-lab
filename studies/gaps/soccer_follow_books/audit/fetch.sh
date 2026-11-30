#!/bin/bash
# audit fetcher: fetch.sh <tag> <root> <open|noopen>; one file at a time, neutral UA, 429 -> sleep 90, 403 final
set -u
TAG=$1; ROOT=$2; OPEN=$3
DAY=${TAG:0:10}; HH=${TAG:11:2}; OUT=$ROOT/$TAG; mkdir -p "$OUT"
UA="research-probe/1.0"
API="https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/$DAY/$HH?limit=1000"
BASE="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH"
get() { # url out
  for a in 1 2 3 4 5; do
    code=$(curl -s -L -A "$UA" --max-time 900 -w '%{http_code}' -o "$2.part" "$1")
    if [ "$code" = 200 ]; then mv "$2.part" "$2"; return 0; fi
    rm -f "$2.part"; echo "$(date -u +%T) $1 http $code" >&2
    [ "$code" = 403 ] && return 3
    if [ "$code" = 429 ]; then sleep 90; else sleep 5; fi
  done; return 1; }
get "$API" "$OUT/list.json" || exit 1
for n in $(python3 -I -c "import json,sys; print('\n'.join(x['path'].split('/')[-1] for x in json.load(open(sys.argv[1]))))" "$OUT/list.json"); do
  if [[ $n == "$TAG.sports.parquet" || $n =~ ^$TAG\.sports\.p[0-9]+\.parquet$ || ( $OPEN == open && $n == "$TAG.opening_state.parquet" ) ]]; then
    get "$BASE/$n" "$OUT/$n" || exit 1
  fi
done
echo "$(date -u +%T) done $TAG"
