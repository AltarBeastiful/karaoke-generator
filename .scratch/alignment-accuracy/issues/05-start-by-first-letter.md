# Start correction by first letter

Status: resolved

Spec: ../spec.md

The single 20 ms early shift becomes one chosen by the word's first letter (vowel, s/z, plosive, other), fit leaving each scored song out. Pins are not shifted.

Measured with `scripts/benchmark.py score --against`; every song that gets worse is named below.

## Comments

Shipped with vowel 55, s/z 55, plosive 5, other 15 ms (before: 20 ms for all). Fit on starts off by under 0.4 s;
across the 20 leave-one-out fits each value moves by at most 5 ms.

Leaving each scored song out: within 0.1 s 83.4 -> 84.6%, within 0.3 s 94.4 -> 94.4%, words >1 s 164 -> 164.
Worse than the step before at 0.1 s: Lower Loveday 88.7 -> 88.2, Ridgway 74.7 -> 74.3, Explosive Ear Candy 92.1 -> 91.3.
At 0.3 s: Color Out 93.8 -> 93.3, Ridgway 85.5 -> 85.2, Rxbyn 96.8 -> 96.6, Tom Orlando 94.0 -> 93.6.
Against the start, with the shipped values: only Explosive Ear Candy is worse at 0.1 s (92.1 -> 91.3)
and only Rxbyn at 0.3 s (97.3 -> 96.6). A shifted start never passes the word before it or a pin.
