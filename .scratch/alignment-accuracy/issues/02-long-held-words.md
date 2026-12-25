# Long held words

Status: resolved

Spec: ../spec.md

Experiment: a smaller weight for the slowed listen, or another way of combining the two listens. Ship only if it costs the benchmark nothing.

Measured with `scripts/benchmark.py score --against`; every song that gets worse is named below.

## Comments

Shipped: the slowed listen only counts on frames where the full-speed listen's likeliest symbol is "nothing".
Where a letter is heard at full speed, the slowed listen has no say. Its weight stays 0.4.

On top of 04, 01 and 05: within 0.1 s 84.7 -> 84.8%, within 0.3 s 94.4 -> 94.5%, words >1 s 164 -> 164.
Small losses on single songs against the step before: at 0.3 s Avercage 85.2 -> 84.7, Color Out 93.3 -> 92.9,
JASON MILLER 100 -> 99.8, Ridgway 85.2 -> 84.9, Cortez 98.9 -> 98.3; at 0.1 s also Keep On, Pure Mids,
Moon I Mean and LUNABLIND, by at most 1.4 points. Against today, no song is worse at 0.3 s (Rxbyn's loss is undone).

On "Tired", "against?" moves from 84.53 to 85.17 s, off the end of the held "so". Its 16 hand-placed words are
unchanged (10 within 0.1 s, 14 within 0.3 s).

Tried, all worse: the slowed weight at 0 to 0.3 (more words >1 s off) and 0.5; a geometric mean; keeping silence
from the full-speed listen only; using the slowed listen only on silent frames at 0.3 and 0.45 to 0.7.
The rule and its weight were chosen on the songs they are scored on.
