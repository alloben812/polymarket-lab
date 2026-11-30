#!/bin/bash
# Main run (protocol section 2): 240 hours, even hours first, 3 worker processes.
D=/home/user/polymarket-lab/data/exchange_sweep_books
S=/home/user/polymarket-lab/studies/gaps/exchange_sweep_books
mkdir -p $D/logs
Q=$D/logs/queue.txt
: > $Q
for par in 0 1; do for day in 20 21 22 23 24 25 26 27 28 29; do for h in $(seq 0 23); do
  if [ $((h % 2)) -eq $par ]; then printf "2026-11-%sT%02d\n" $day $h >> $Q; fi
done; done; done
cat $Q | xargs -P 3 -I{} sh -c "python3 -I $S/sweep.py {} >> $D/logs/{}.log 2>&1"
echo ALLDONE >> $D/logs/main.done
