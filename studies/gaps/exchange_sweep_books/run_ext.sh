#!/bin/bash
# Extension (protocol section 2): small categories only, 2026-11-02..06 first, then back from 2026-11-19. Labelled extension.
D=/home/user/polymarket-lab/data/exchange_sweep_books
S=/home/user/polymarket-lab/studies/gaps/exchange_sweep_books
CATS=ai,business,earnings,economy,elections,esports,finance,geopolitics,politics,pop-culture,science,tech,uncategorised,unknown,world
mkdir -p $D/ext_logs
Q=$D/ext_logs/queue.txt; : > $Q
for day in 2026-11-02 2026-11-03 2026-11-04 2026-11-05 2026-11-06 2026-11-19 2026-11-18 2026-11-17 2026-11-16 2026-11-15 2026-11-14 2026-11-13 2026-11-12 2026-11-11 2026-11-10 2026-11-09 2026-11-08 2026-11-07; do
  for h in $(seq 0 23); do printf "%sT%02d\n" $day $h >> $Q; done
done
cat $Q | xargs -P 2 -I{} sh -c "[ -f $D/ext_logs/STOP ] || python3 -I $S/sweep.py {} --cats $CATS --outdir $D/ext_hours >> $D/ext_logs/{}.log 2>&1"
echo ALLDONE >> $D/ext_logs/ext.done
