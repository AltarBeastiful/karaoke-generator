# Waiting inside a line

Status: resolved

Spec: ../spec.md

The search pays 0.02 a frame for waiting between two words of one line, nothing between lines.

Measured with `scripts/benchmark.py score --against`; every song that gets worse is named below.

## Comments

Shipped, before 01. Within 0.1 s 82.0 -> 82.4%, within 0.3 s 93.7 -> 94.3%, words >1 s 189 -> 164.
9 songs better at 0.1 s and none worse. At 0.3 s 10 better, 1 worse: Rxbyn - Bad Side 97.3 -> 97.0%.
The cost also applies between the letters of a word, as in the experiment that gave the value.
