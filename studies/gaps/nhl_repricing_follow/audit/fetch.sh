#!/bin/bash
# Auditor's own fetcher. usage: fetch.sh <YYYY-MM-DDTHH> <raw_root>
# Lists the hour folder on HF and downloads opening_state + sports.parquet / sports.pN.parquet. Neutral UA.
set -u
TAG=$1; ROOT=$2; DAY=${TAG:0:10}; HH=${TAG:11:2}; OUT=$ROOT/$TAG; mkdir -p "$OUT"
UA="research-probe/1.0"
REPO="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive"
get() { # url out
  for a in 1 2 3 4; do
    code=$(curl -s -L -A "$UA" --max-time 900 -w '%{http_code}' -o "$2.part" "$1")
    if [ "$code" = "200" ] && [ -s "$2.part" ]; then mv "$2.part" "$2"; return 0; fi
    echo "$TAG http $code attempt $a $1" >&2; rm -f "$2.part"
    [ "$code" = "403" ] && return 1
    if [ "$code" = "429" ]; then sleep 120; else sleep 15; fi
  done
  return 1
}
get "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/$DAY/$HH?limit=1000" "$OUT/list.json" || exit 1
for n in $(python3 -I -c "import json,sys; print('\n'.join(x['path'].split('/')[-1] for x in json.load(open(sys.argv[1]))))" "$OUT/list.json"); do
  if [[ $n == "$TAG.opening_state.parquet" || $n == "$TAG.sports.parquet" || $n =~ ^$TAG\.sports\.p[0-9]+\.parquet$ ]]; then
    get "$REPO/resolve/main/v3.1/$DAY/$HH/$n" "$OUT/$n" || exit 1
  fi
done
exit 0
