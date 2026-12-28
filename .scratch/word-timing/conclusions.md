# Word timing: what to conclude, and what to do (2026-12-28)

An independent check of the benchmark, on saved data only. No aligner or AI review was run.
"Words to fix" = start or end more than 0.3 s from the hand timing. Every version compared is after the AI review.

## Recommendation

**Lift the hold on Echora, and use it as the second aligner, in the place HyperSync has now. Do not let it place the words.**
First try it on three to five of your own French songs.

- Any second aligner is far better than the app today. That result is solid, in both languages.
- Echora is the better of the two. That is clear in English, and likely but less certain in French.
- Echora placing the words is not measurably better than Echora as second aligner, needs more app changes, and drops the MMS_FA starts you trust.
- The app needs little or no change: the HyperSync setting runs any command that answers in the same format.

## Verified figures

I recomputed the headline figures from the report's data, and they all hold.

| | App today | HyperSync second | Echora second | Echora places |
|---|---|---|---|---|
| French (19 songs, 5,461 words): to fix | 621 | 398 | 294 | 270 |
| French: starts > 1 s off | 128 | 86 | 23 | 26 |
| English (20 songs, 5,693 words): to fix | 696 | 296 | 237 | 232 |
| English: starts > 1 s off | 122 | 71 | 48 | 45 |

### How solid the differences are

The range is a 95% interval from resampling songs. It covers the choice of songs, not the luck of a single review run.

| Change in words to fix | French | Songs better / same / worse | English | Songs better / same / worse |
|---|---|---|---|---|
| Echora second, against today | -327 (-535 to -174) | 17 / 1 / 1 | -459 (-582 to -341) | 20 / 0 / 0 |
| HyperSync second, against today | -223 (-342 to -122) | 15 / 3 / 1 | -400 (-522 to -286) | 20 / 0 / 0 |
| Echora second, against HyperSync second | -104 (-246 to -2) | 12 / 2 / 5 | -59 (-104 to -17) | 14 / 3 / 3 |
| Echora places, against Echora second | -24 (-91 to +18) | 3 / 9 / 7 | -5 (-27 to +17) | 7 / 8 / 5 |

- **One French song carries much of Echora's lead over HyperSync.** Without "Christmas avec toi", words to fix are 301 (HyperSync),
  258 (Echora second) and 242 (Echora places), and the first gap could be chance (-102 to +14). Starts > 1 s are then level: 24, 23 and 26
  (today: 66).
- **On ordinary words, leaving out "oh", "ah", "yeah" and the like, Echora second still leads in French:** 143 to fix against 189, 13 songs better
  and 4 worse (-89 to -7). So the lead is not only that one song.
- **The two Echora roles are level.** "Les files d'attente" (67 against 39) makes the French gap. On ordinary French words the second-aligner role
  is slightly ahead, 143 against 155.
- **Review luck:** an earlier setup (HyperSync on deux) was reviewed twice. Both runs left 355 words to fix, but single songs moved by up to 11.

## What is still wrong with Echora

- **Wordless singing.** In French, "oh", "ah" and similar are 5% of the words but 151 of the 294 left to fix (Echora second), and 17 of its 23
  starts > 1 s. Only 2.8% of the other words need fixing. In English they are 2% of the words and 45 of 237 fixes. Echora's own card says these lines are its weakest.
- **A few songs.** Five songs hold 72% of the French fixes: Les files d'attente, Mes Larmes, Christmas avec toi, Don Valdes, Pluie d'entre deux saisons.
  In English five hold 60%: Embers, Tom Orlando, Pure Mids, HILA, Bad Side.
- **Repeated hooks** lose their place: "not the one baby" (Tom Orlando, 3:19, up to 17 s off), "find that fire" (Fire Inside, 4:26), "hey hey heya" (Confession, 0:16, 12 s off).
- **More ends than starts.** With Echora second, 156 of 294 French fixes and 127 of 237 English ones have a good start and a bad end. In French most of
  those ends are too early (127 against 29). Wrong starts are more often early than late in French (87 against 51), about even in English.
- **The reference is probably not to blame.** 59% of French reference ends (71% in English) equal the next word's start. But for the 78 French ends that Echora
  puts too early on such words, the voice is still loud in 76 of the missing stretches. Echora stops too soon. (Judged from the vocal track's loudness, not by ear.)

### Cheap rules, tried on the saved data

| Rule | Echora second, French | English | Verdict |
|---|---|---|---|
| Lengthen a word while the voice stays above half its peak, by 1 s at most, never past the next word | 294 → 275, no song worse | 237 → 228, 5 songs worse | Promising and small |
| Always stretch a word to the next one across gaps up to 0.5 s | 381 | 315 | Harmful |
| Use Echora's longer `end_ms` | 295 | 260 | No |
| Shift every start by 0.02 to 0.05 s | 300 to 308 | 240 to 253 | No |

The first rule's setting was picked while looking at these same songs in both languages, so expect less elsewhere. The English gain could be chance (-25 to +5).

## Limits

- **Tuning.** Echora's authors say they chose the model with these very songs in view. HyperSync's authors publish scores on them too. MMS_FA has no known
  such advantage. The lead over the app today is probably too large to be only that. The lead over HyperSync could shrink.
- **Your songs are not measured.** Toi et Moi is good (14 words to fix today, 3 with HyperSync, 0 with Echora second), but it is one song and its reference leans to MMS_FA.
  These tests also used exact lyrics; pasted lyrics may miss words.
- **One review run per version.** The notes say the reviewer was always Sonnet 5.6. The logs confirm it for all French runs and both English Echora runs;
  I found no record in the logs of the English "today" and HyperSync runs.
- **Run time.** On this laptop, two songs at a time: about 1 minute a French song, 2 minutes an English one (44 to 163 s). HyperSync took 34 to 60 s in French.
  Not measured on the server, which has 2 ARM cores, 11 GB and no GPU. Echora's two model files are 2.7 GB together. The server could be the real obstacle.
- **Align again** goes back to the app's own ends, and **Fix marked** does not use the second aligner. Neither was tested with Echora.
- **Licences.** Echora's weights are non-commercial, as are HyperSync's and MMS_FA's. Its code is AGPL-3.0: fine for personal use as a separate program, to be
  looked at again if you share the app.

## Next steps, in order

1. **Write a small Echora script outside the app** that answers like `scripts/hypersync_align.py`. The matching code already accepted Echora's times for all these songs.
   Still to settle: it must be told French or English, and the making record would say "HyperSync".
2. **Try three to five of your own French songs**, today's app against Echora second, without knowing which is which. Include one with many "oh" or "ah". Count the
   words you would correct, and listen to the ends.
3. **Measure time and memory on the server**, or on Modal, before deciding where it runs.
4. **If both go well, turn it on**, and give the setting a neutral name.
5. **Then** try the "lengthen while the voice is loud" rule on songs not used here.

**What would change my mind:** Echora is no better than today on your own songs, or adds big start errors there; or it is too slow or too big for the server and Modal is
not wanted. If only Echora fails there, HyperSync as second aligner is still well worth turning on.

## Not worth doing

- Setting up HyperSync on the server first: similar work for a smaller gain. Keep it as the fallback.
- Making Echora place the words, or paying for more review runs to separate its two roles.
- More runs on these 39 songs to choose between aligners. New songs tell more.
- Stretching every word to the next, or shifting all starts.

## Where the existing write-ups are wrong or overstated

- **"Echora beats HyperSync in both roles"** (report, French): true of the totals, overstated as a finding. The starts > 1 s gap (86 against 23) comes from one song.
- **"HyperSync makes more big start mistakes than MMS_FA"** (report, French): only without the review. After it, 86 against 128.
- **"French is not measured"** (README, "A second aligner"): out of date.
- **"About 2 minutes a song"** (handoff): right for English; French songs took about 1 minute.
