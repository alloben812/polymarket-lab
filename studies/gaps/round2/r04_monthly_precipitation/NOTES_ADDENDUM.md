# RND2-04 addendum to NOTES_IMPL.md (written 2026-12-01 before any deciding number; NOTES_IMPL.frozen.md is unchanged)

Case the frozen notes leave open: when the greedy cover of all windows needs fewer than 40 hours, the remaining hour files of the 40-hour allowance
are used as follows (decided before any hour was fetched and before any book was seen). Round-robin extension: k = 1, 2, ...; for each open window in the order
(winner windows by decision time, then dead windows by decision time) the hour that is k hours after the window's decision hour is added when it lies before the
leg's closedTime, is not already planned and is not later than 2026-11-30T23; stop at 40 hours. The deciding number is a lower bound on the full-life value in any case
(unfetched hours are not evaluated). This is reported under deviations as a reading of "until 40" / "only around decision times".
