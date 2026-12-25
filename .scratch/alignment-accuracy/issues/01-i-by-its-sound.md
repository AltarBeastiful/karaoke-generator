# "I" by its sound

Status: resolved

Spec: ../spec.md

For alignment only, i / i'm / i'll / i've / i'd are looked for as "a" + their letters, in English lyrics only. Displayed text is unchanged.

Measured with `scripts/benchmark.py score --against`; every song that gets worse is named below.

## Comments

Shipped. Alone it did not help: words more than 1 s off went from 189 to 200 and Color Out fell from 92.9 to 86.2% within 0.3 s,
because nothing kept the added "a" next to its "i". So it was built after 04, as the spec's table had measured it.

On top of 04: within 0.1 s 82.4 -> 83.4%, within 0.3 s 94.3 -> 94.4%, words >1 s 164 -> 164.
Against the start (04 + 01): 16 songs better at 0.1 s and none worse; at 0.3 s 13 better, 1 worse: Rxbyn - Bad Side 97.3 -> 96.8%.
English is recognised by the share (8%) of a short list of words that are common in English and rare elsewhere.
