#!/bin/bash
# information variants of the event rule (NOTES_IMPL.md, After the restart, item 4); one process at a time
cd "$(dirname "$0")"
for v in "hold120 120000 9800" "hold900 900000 9800" "thr970 300000 9700" "thr990 300000 9900"; do
  set -- $v
  export R02_EVDIR=ev_$1 R02_HOLD_MS=$2 R02_THR=$3
  python3 -I events.py S
  python3 -I events.py F
done
