#!/bin/bash
# usage: fetch_hour.sh <YYYY-MM-DDTHH> <raw_root> <categories regex, e.g. 'politics|finance'> [open|noopen]
# Downloads the hour's opening_state and the lean data files of the named categories (all split parts .pN; never
# provenance, twin_check, mirror/book audit, verify, x_market_index) into <raw_root>/<tag>/. UA research-probe/1.0.
# One file at a time. 3 attempts; 429 -> 90 s pause; 403 final. Exit 0 on success, 1 on failure.
set -u
TAG=$1; ROOT=$2; CATS=$3; OPEN=${4:-open}
DAY=${TAG:0:10}; HH=${TAG:11:2}
OUT=$ROOT/$TAG
mkdir -p "$OUT"
UA="research-probe/1.0"
BASE="https://huggingface.co/datasets/chitoyuuri/polymarket-l2-v3-1-archive/resolve/main/v3.1/$DAY/$HH"
get() {  # get <name>; prints http code of the last attempt; 0 on success
  local n=$1 a code
  for a in 1 2 3; do
    code=$(curl -s -L -A "$UA" --max-time 900 -w '%{http_code}' -o "$OUT/$n.part" "$BASE/$n")
    if [ "$code" = "200" ] && [ -s "$OUT/$n.part" ]; then mv "$OUT/$n.part" "$OUT/$n"; echo 200; return 0; fi
    rm -f "$OUT/$n.part"
    if [ "$code" = "404" ]; then echo 404; return 1; fi
    echo "get $n http $code attempt $a" >&2
    if [ "$code" = "403" ]; then echo 403; return 1; fi
    if [ "$code" = "429" ]; then sleep 90; else sleep 10; fi
  done
  echo "$code"; return 1
}
fail=0
if [ "$OPEN" == "open" ]; then c=$(get "$TAG.opening_state.parquet"); [ "$c" = "200" ] || fail=1; fi
for cat in $(echo "$CATS" | tr '|' ' ' | sed 's/\\//g'); do
  c=$(get "$TAG.$cat.parquet")
  if [ "$c" = "404" ]; then
    k=1
    while :; do
      c=$(get "$TAG.$cat.p$k.parquet")
      [ "$c" = "200" ] || break
      k=$((k+1))
    done
    [ "$c" = "404" ] || fail=1
    [ $k -gt 1 ] && echo "$TAG $cat parts $((k-1))" >&2
  elif [ "$c" != "200" ]; then fail=1; fi
done
exit $fail
