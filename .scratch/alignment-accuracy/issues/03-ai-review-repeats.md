# AI review and repeated lines

Status: wontfix

Spec: ../spec.md

A clearly heard word is not moved on the ground that another copy of its line is spaced differently. Order, pause and pin rules stay.

Measured with `scripts/benchmark.py score --against`; every song that gets worse is named below.

## Comments

Not shipped: both wordings tried made the review worse. 20 songs, claude-sonnet-5-6, one run each, on the new aligner:

| | within 0.1 s | within 0.3 s | words >1 s off |
|---|---|---|---|
| no AI | 84.8% | 94.5% | 164 |
| old prompt (kept) | 86.0% | 95.7% | 88 |
| repeats only below confidence 0.1, enforced in code (`copy_of`) | 85.2% | 95.0% | 149 |
| repeats still locate a far-off phrase, no single clear word moved for spacing | 85.6% | 95.2% | 134 |

Most of the loss is one song, LUNABLIND - Vision: 100% within 0.3 s with the old prompt, 89-90% with either new one.
The model needs repeated lines to find where a misplaced phrase belongs, and either wording made it hold back.
With one run each, small differences are noise. The complaint behind this ticket (a word moved far off to copy
another chorus) is therefore still there; fix it by hand or with Mark wrong.

For comparison, today's aligner and old prompt (saved run): 83.0%, 94.7%, 136.
