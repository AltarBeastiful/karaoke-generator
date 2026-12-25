# Optional parenthesised words

Status: wontfix

Spec: ../spec.md

Words in parentheses may be skipped at a price per letter; a skipped word takes no time and is flagged as not heard. Lyrics without parentheses align as before. The help mentions it.

Measured with `scripts/benchmark.py score --against`; every song that gets worse is named below.

## Comments

Shipped. A parenthesis (outermost, within one block) is left out or kept as a whole, at 5 per letter.
A pinned word inside one is kept, and the words on each side of it are left out or not by themselves.
A left-out word is treated exactly as an unalignable one: the word before ends where its last letter was heard,
and on screen the left-out word fills until the next word. The AI lyrics split is now refused if it moves a parenthesis.

No benchmark song has parentheses, so their scores are unchanged. Simulated, 4 lines a song:

| | lines skipped | heard words within 0.3 s | words >1 s off |
|---|---|---|---|
| no parentheses | | 94.5% | 164 |
| unsung lines added | | 90.2% | 269 |
| unsung lines added, in parentheses | 91% | 93.7% | 192 |
| sung lines put in parentheses | 5% | 93.8% | 222 |

So parentheses around words that are sung are not free. Per word instead of as a whole: 87% and 8% skipped.
Price 4 skips more sung lines (11%), price 6 none but only 72% of the unsung ones. Untested on real backing vocals.

Taken out again on 2026-12-25: words in parentheses are sung and must not be left out. What the person wanted
dropped is what square brackets hold, which is information and not lyrics; lyrics.parse now removes it.
