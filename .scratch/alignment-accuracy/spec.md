# Placing words where they are sung

Status: resolved. Changes 3 and 6 are not in (tickets 03 and 06): stories 8 to 16 are not met.

## Problem Statement

Some words are still placed wrong after alignment and after the AI timing review, and I have to find and fix them by hand.

- "I" and "I'm" start too early or too late, because the singer sings "ah-ee" and the aligner looks for a short "i".
- A word held long, such as a long "so", loses the end of its vowel to the next word, which then starts most of a second early.
- A whole phrase, or one word torn off its line, lands far from where it is sung.
- Lyrics often hold backing vocals or lines that are not sung in my recording. The aligner must place them anyway, and they push sung words out of place.
- The AI timing review sometimes moves a word far off only to make it match the spacing of the same line elsewhere in the song.

## Solution

The aligner places more words where they are sung, without my doing anything. I can put words in parentheses in the lyrics to say they may not be sung: the aligner places them if it hears them and otherwise leaves them out of the timing and flags them. The AI timing review no longer moves a word on the evidence of repeated lines alone.

Each change is kept only if the measured accuracy says it helps.

## User Stories

1. As a person making a karaoke of an English song, I want "I" to start when I hear it, so that the highlight does not run ahead of the singer.
2. As a person making a karaoke, I want "I'm", "I'll", "I've" and "I'd" handled like "I", so that pickups at the start of a line are on time.
3. As a person making a karaoke, I want my lyrics shown exactly as I typed them, so that a change in how the aligner listens never changes the words on screen.
4. As a person making a karaoke in another language, I want the English "I" rule left off, so that a language where "i" is another word is not harmed.
5. As a person making a karaoke, I want a long held word to keep its whole length, so that the next word does not start in the middle of it.
6. As a person making a karaoke, I want the words of one line to stay together unless the singer really waits, so that no word is torn away from its line.
7. As a singer, I want a word's highlight to start on its sound, vowel, "s" or consonant alike, so that it does not feel late or early.
8. As a person making a karaoke, I want to put backing vocals in parentheses, so that they do not push the lead words out of place.
9. As a person making a karaoke, I want a parenthesised word that is sung to be timed like any other, so that marking it costs nothing when the aligner hears it.
10. As a person making a karaoke, I want a parenthesised word that is not heard to be left out of the timing, so that the words around it are placed correctly.
11. As a person making a karaoke, I want every left-out word flagged for review, so that I can listen and either time it or remove it.
12. As a person making a karaoke, I want a flagged left-out word to stay in the lyrics and in the editor, so that nothing I typed disappears.
13. As a person fixing a song, I want a pinned word in parentheses to stay where I put it, so that the aligner never leaves out what I timed myself.
14. As a person making a karaoke, I want words without parentheses never left out, so that the aligner cannot drop sung words on its own.
15. As a person making a karaoke, I want the "How to fix a song" help to mention parentheses, so that I know the option exists.
16. As a person making a karaoke with AI review, I want the AI not to move a word just because another chorus spaces it differently, so that a good placement is not spoiled.
17. As a person pressing **Align again**, I want the same improvements as on a first run, so that a re-time is not worse than a new karaoke.
18. As a person pressing **Align again**, I want pinned words to stay exactly where they are, so that my work is safe.
19. As a person with karaoke already made, I want them left as they are, so that nothing changes until I re-time one.
20. As the owner of the app, I want processing time and server memory about the same as now, so that the small server keeps up.
21. As the maintainer, I want each change measured separately on the benchmark, so that I know what each one is worth and can drop one that does not help.
22. As the maintainer, I want the songs that get worse listed by name, so that an average does not hide a regression.

## Implementation Decisions

Build in this order, one ticket per change, each measured before the next.

1. **"I" by its sound.** For alignment only, the letters of "i", "i'm", "i'll", "i've" and "i'd" become "a" followed by the word's letters. Displayed text and the stored document keep the word as typed. It applies only when the lyrics are recognisably English, judged deterministically from the words themselves; there is no language setting.
2. **Long held words.** The slowed listen makes the aligner give the end of a long vowel to the next word on at least one real song. Try a smaller weight for the slowed listen first, then other ways of combining the two listens. This one is an experiment: if nothing helps without costing the benchmark, record that and change nothing.
3. **AI timing review.** The prompt stops inviting the model to copy spacing from other copies of a line. A repeated line may support a change only for a word the aligner had very low confidence in; a clearly heard word is not moved on that ground. The existing rules (order, pauses, pinned words) stay.
4. **Waiting inside a line.** The alignment search pays a small cost for each frame it waits between two words of the same line, and nothing for waiting between lines. The measured value was 0.02 per frame.
5. **Start correction by first letter.** The single early shift of 20 ms becomes a shift chosen by the word's first letter: vowels, "s"/"z", plosives, the rest. Values come from the benchmark songs, leaving each scored song out of its own fit. Pinned words are not shifted.
6. **Optional parenthesised words.** Words inside parentheses in the lyrics may be skipped by the alignment search at a price per letter (5 in the experiment). A skipped word takes no time, sits where the previous word ends and carries its own flag saying it was not heard, as a word that cannot be aligned does today. Lyrics with no parentheses align exactly as without this change. Section labels such as "(Chorus)" are still dropped as now.

The whole-song alignment keeps one entry point for a first run and for **Align again**; pins still cut the song into stretches.

## Testing Decisions

A good test gives the aligner or the review a made-up input whose right answer is known and checks the word times and flags that come out. It does not inspect the search's internal tables or the prompt's exact wording.

Two existing seams, no new ones:

- **The whole-song aligner with the sound model replaced** by hand-made letter probabilities, as the pinned-alignment tests do. It covers changes 1, 2, 4, 5 and 6: an "I" sung as "ah-ee", a long vowel before a word starting with a vowel, a gap inside a line against a gap between lines, the shift per first letter, a parenthesised word heard and not heard, a pinned one, and lyrics without parentheses giving the same result as before.
- **The AI timing review with a fake model**, as the review tests do. It covers change 3: what the code accepts or refuses. The prompt wording is judged by running it, not by a test.

Accuracy is not a test. It is measured with the benchmark script on the 20 English songs with hand-made word times: median, mean, within 0.1 s, within 0.3 s, words more than 1 s off, and songs better and worse. A change ships only if it helps overall and every song that gets worse is named in the ticket. The person's song "Tired", with 16 hand-placed words, is a second check; its audio and times stay outside the repository.

## Out of Scope

- Line timings from the lyrics service. Only simulated ones have shown a gain; on the four benchmark songs with real ones they changed almost nothing.
- A different or singing-trained sound model.
- A stronger AI model: Opus did no better than Sonnet at **Fix marked**.
- Flagging lines where separate listens disagree.
- Wordless refrains ("oh", "la"), the second largest cause of error.
- Re-timing karaoke already made.

## Further Notes

Measured without the AI review on the 20 songs, each row added to the one above (from experiments, not yet rerun in the app's code):

| | within 0.1 s | within 0.3 s | words more than 1 s off |
|---|---|---|---|
| today | 82.0% | 93.7% | 189 |
| + waiting inside a line | 82.4% | 94.3% | 164 |
| + "I" as "ai" | 83.4% | 94.4% | 164 |
| + shift by first letter | 84.6% | 94.4% | 164 |

- Two songs got slightly worse with these: Rxbyn (within 0.3 s, 97.3 to 96.6%) and Explosive Ear Candy (within 0.1 s, 92.1 to 91.3%).
- The waiting cost and the skip price were chosen on the songs they are scored on; only the shifts were cross-validated.
- On "Tired", "I" as "ai" brought two marked words to within 0.12 s of the hand-placed times. A third ("against?") was right without the slowed listen, judged from the loudness and hiss of the vocals, not yet confirmed by ear.
- Parentheses, simulated with four unsung lines a song: accuracy within 0.3 s fell from 94.4 to 89.7%; with them optional at price 5, 93% of unsung and 5% of sung lines were skipped. Untested on real backing vocals.
- Keeping a skipped word on screen as typed is an assumption; removing it from the video was not discussed.
- The experiment scripts and findings are in `~/.cache/karaoke-bench/diagnosis/`, outside the repository.
