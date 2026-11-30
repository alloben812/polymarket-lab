#!/bin/bash
# usage: fetch.sh <tag> <raw_root>   one archive hour: opening_state + crypto parquet (all parts). UA research-probe/1.0.
set -u
TAG=$1; ROOT=$2; DAY=${TAG:0:10}; HH=${TAG:11:2}; OUT=$ROOT/$TAG; mkdir -p "$OUT"; UA="research-probe/1.0"
BASE="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH"
for a in 1 2 3; do
  code=$(curl -s -A "$UA" -w '%{http_code}' "https://huggingface.co/api/datasets/chitoyuuri/polymarket-l2-v3-1-archive/tree/main/v3.1/$DAY/$HH?limit=1000" -o "$OUT/list.json")
  [ "$code" = 200 ] && break; echo "list $TAG $code" >&2; [ "$code" = 403 ] && exit 1; [ "$code" = 429 ] && sleep 95 || sleep 10
done
[ "$code" = 200 ] || exit 1
for n in $(python3 -I -c "import json,sys;print('\n'.join(x['path'].split('/')[-1] for x in json.load(open(sys.argv[1]))))" "$OUT/list.json"); do
  if [[ $n == "$TAG.opening_state.parquet" || $n =~ ^$TAG\.crypto(\.p[0-9]+)?\.parquet$ ]]; then
    for a in 1 2 3; do
      code=$(curl -s -L -A "$UA" --max-time 900 -w '%{http_code}' -o "$OUT/$n.part" "$BASE/$n")
      [ "$code" = 200 ] && { mv "$OUT/$n.part" "$OUT/$n"; break; }
      echo "get $n $code" >&2; rm -f "$OUT/$n.part"; [ "$code" = 403 ] && exit 1; [ "$code" = 429 ] && sleep 95 || sleep 10
    done
  fi
done
ls "$OUT"/*.crypto*.parquet >/dev/null && ls "$OUT"/*.opening_state.parquet >/dev/null
