# Echora as second aligner, tried blind on my own French songs

Status: ready-for-human (built; the trial waits for the user to listen to Je sais, see handoff.md)

Steps 1 and 2 of `conclusions.md`. The app's own code does not change.

## Problem Statement

After the AI review, about one word in nine still needs fixing by hand in a French karaoke. On 39 hand-timed songs, a second
aligner called Echora cut the words to fix by more than half (French 621 to 294, English 696 to 237).

I cannot use that yet, for two reasons:

- Echora only runs through benchmark scripts. The app cannot call it.
- Those songs are not mine, and Echora's authors chose their model with them in view. I do not know whether it helps on the songs I
  sing. If I compare the two while knowing which is which, I may hear what I expect to hear.

## Solution

1. **A command that runs Echora** and answers exactly as the HyperSync command does. The app's existing second-aligner setting can
   then run it. It stays off unless that setting names it.
2. **A blind trial.** I put three to five of my French songs in a folder. Each is timed twice: as the app does today, and with Echora
   as second aligner. A page plays both as A and B without saying which is which, takes me to the passages where they
   differ, and records which one I prefer. It names them only when I have finished, and says whether Echora passed.

## User Stories

Running Echora

1. As the person running the app, I want Echora to run through the second-aligner setting that already exists, so that the app needs no change.
2. As the person running the app, I want it off unless I set it, so that nothing changes for my karaoke until I decide.
3. As the person running the app, I want to go back to HyperSync, or to no second aligner, by changing that one setting, so that trying Echora is safe.
4. As the person running the app, I want French and English lyrics recognised without telling it, so that I do not change a setting for each song.
5. As the person running the app, I want to be able to force the language, so that a wrong guess can be put right.
6. As the person running the app, I want a French song with a few English lines to work, so that common pop lyrics are handled.
7. As the person running the app, I want a word Echora cannot pronounce, such as a lone "?", to be left to the app's own aligner, so that one word does not lose the whole song.
8. As the person running the app, I want a whole line of such words to be left out in the same way, so that Echora does not refuse the song.
9. As the person running the app, I want every word of the lyrics to come back in order with its own spelling, so that accents, apostrophes and capitals never break the match.
10. As the person running the app, I want a karaoke still made when Echora fails, with the reason in its making record, so that a second aligner is never a risk.
11. As the person running the app, I want a clear message when Echora, its models or espeak-ng are missing, so that I know what to install.
12. As the person running the app, I want it to use only model files already on the computer, so that making a karaoke never starts a 2.7 GB download.
13. As the person running the app, I want its working files removed afterwards, so that they do not fill the disk.
14. As the person running the app, I want the install steps written down with exact versions, so that I can do it again on another computer.
15. As the maintainer, I want the command to give the same times as the benchmark did, so that the measured figures apply to it.
16. As the maintainer, I want Echora run as a separate program, so that its AGPL code stays apart from the app's.

Preparing the trial

17. As the listener, I want to add a song by putting its audio and its lyrics in a folder, so that choosing songs takes no commands.
18. As the listener, I want both versions made from the same vocals and the same lyrics, so that only the timing differs.
19. As the listener, I want both versions to go through the AI review with the same reviewer model, so that the comparison is fair.
20. As the listener, I want one failed song reported and the others still made, so that a bad file does not stop the trial.
21. As the listener, I want to run the preparation again after adding a song without redoing the others, so that I do not wait or pay twice.
22. As the listener, I want to be told when a song fell back to no second aligner, so that I do not compare today's app with itself.

Listening

23. As the listener, I want the versions called A and B, drawn at random for each song, so that I cannot learn which is which.
24. As the listener, I want no name, colour, file name or order on the page to give it away, so that the trial stays blind.
25. As the listener, I want to see the lyrics fill in time with the singing, as in the karaoke, so that I judge what a singer would see.
26. As the listener, I want to switch between A and B at the same moment of the song, so that I can compare one passage directly.
27. As the listener, I want a list of the passages where A and B differ, so that I do not listen to whole songs for a few words.
28. As the listener, I want each passage to start a little before the difference, so that I hear it in context.
29. As the listener, I want to answer "A better", "B better", "same" or "both wrong", so that judging a passage is one action.
30. As the listener, I want to mark a version's mistake as "cannot miss", so that big start mistakes count apart from small ones.
31. As the listener, I want differences in where words end listed as well as starts, so that early cut-offs are judged too.
32. As the listener, I want to hear the whole song with either version, so that I can also judge the general feel.
33. As the listener, I want to choose between the full song and the vocals alone, so that I can hear a quiet word clearly.
34. As the listener, I want my answers kept if I close the page, so that I can do the trial in several sittings.
35. As the listener, I want to change an answer before the end, so that a slip does not count.
36. As the listener, I want to work with the keyboard, so that my eyes stay on the lyrics.

The result

37. As the listener, I want the names shown only when every passage of every song has an answer, so that early results do not sway me.
38. As the listener, I want the result per song and in total, so that I can see whether one song carries it.
39. As the listener, I want the pass rule fixed before I listen, so that I do not bend it afterwards.
40. As the listener, I want to save the answers to a file, so that they can be added to the notes.
41. As the maintainer, I want the outcome written in the handoff, whichever way it goes, so that nobody repeats the trial.

## Implementation Decisions

**The Echora command**

- It keeps the contract of the present second-aligner command: one JSON object on stdin, `{"audio": path, "lines": [text, ...]}`, and on the last line of
  stdout `{"lines": [{"words": [{"text", "start", "end", "skipped"}]}]}`, times in seconds. Everything else it says goes to stderr.
- It answers with **one entry per word of the lyrics**, in order, with the lyrics' own spelling. Echora answers in syllables; a word starts with its first
  syllable and ends with its last. A word with no syllable is given as skipped. So the app's check, that the answer's letters are the song's, always holds.
- A line with nothing to pronounce is not sent to Echora, which would refuse the whole song. Its words are given as skipped.
- Word ends are Echora's **acoustic** ends, not its stretched ones: those are what was measured (on English Kim vocals, 290 words to fix against 312).
- Echora is started as its own command-line program, not imported. Settings are those of the benchmark, which are its model card's.
- Models: `echora-kara-700m-muq` and `MuQ-large-msd-iter`, both from local folders named by environment variables, with downloads disabled. Code at
  commit `36924a8`, Python 3.12, in an environment of its own.
- Language: Echora's own detection, limited to French and English, with an environment variable to force one. The benchmark always named the language, so
  detection is **untested**: before relying on it, check that it is right on the lyrics of all 39 benchmark songs. If any is wrong, require the variable instead.
- Its confidence figures are not passed on: the app does not use a second aligner's confidence.
- The README's section on the second aligner gains Echora: install steps, licences (weights non-commercial, code AGPL-3.0) and the measured figures.

**The trial**

- Input: a folder with, for each song, an audio file and a text file of the same name holding its lyrics.
- Two versions per song: **today** (the app's aligner, then the AI review) and **Echora second** (the same, with the review shown Echora's starts, and Echora's
  ends taken where the starts agree within 0.3 s). They use the app's own functions, in the pipeline's order.
- Shared by both versions: the Kim vocals, the lyrics (the AI lyrics review runs once, before the versions part), the pauses and the first alignment.
- The reviewer is pinned to Sonnet 5.6 for both, as in the French benchmark. Without a pin it follows Claude Code's default model, which has changed once already.
- Each song costs one separation, two alignments, one lyrics review and two timing reviews. Finished steps are kept and not redone.
- A **passage** is a run of words where the versions differ by more than 0.3 s in a start or an end. Runs less than 2 s apart are joined. It plays from 2 s before to 1 s after.
- A and B are drawn at random per song, once, and stored. The page's data calls them only A and B; the key is kept in a separate file, read when all is answered.
- The page is a local one beside the existing timing report, and reuses its way of showing lyrics and playing sound. It is a tool for this trial, not part of the app.
- **Pass rule, fixed now.** Echora passes if both hold:
  1. over all songs, it is preferred in more passages than today's app, and in no fewer in at least three quarters of the songs;
  2. it has no more "cannot miss" mistakes than today's app, over all songs.
- **Changed 2026-12-28:** the user has one song, Je sais, so the trial runs on it alone, with the same pass rule. The result says how little one song proves.
  More can be added later: each is drawn afresh, and answers already shown stay locked.
- Songs, as first planned: three to five French ones, at least one with many "oh" or "ah", where Echora is weakest. Je sais may be one. Toi et Moi may not: its results are already known.

## Testing Decisions

- A good test gives the command a request and looks at its answer, as the app does. It does not look at which functions ran or how the settings are passed.
- **One seam: the second-aligner command**, which exists already. Tests start the real script through the app's own function for running a second aligner,
  with a small stand-in for the Echora program that writes a known answer. No model is needed, so they run with the ordinary test suite.
- To cover: syllables joined into words; accents, apostrophes and capitals; a lone "?"; a line with nothing to pronounce; extra text printed by Echora; Echora failing;
  models missing; a forced language; working files removed.
- Prior art: the present tests of the second aligner, which run a small stand-in script and check both the answer and the reason for a failure.
- **Check against the real model, by hand, once:** on one French and one English benchmark song with Kim vocals, the command's times equal the saved
  benchmark's to within 0.02 s. This runs outside the test suite.
- The trial page gets no automated tests, as it is used once. Before the listener starts, check in a real browser: play, switch, answer, close and reopen,
  and the result; and that nothing on the page or in its data tells the versions apart.

## Out of Scope

- Any change to the app's code, including the name "HyperSync" in the setting and the making record.
- Turning Echora on for real karaoke, and anything on the server: speed, memory, Modal.
- Echora placing the words. It was level with the second-aligner role.
- **Align again** and **Fix marked**, which do not use a second aligner.
- The rule that lengthens a word while the voice stays loud. It comes after, on songs not used to choose it.
- Languages other than French and English.
- Comparing with HyperSync in the trial. It stays the fallback if Echora fails.

## Further Notes

- **Needed from me before the trial can run:** the songs and their lyrics. Je sais is on this computer already. The Echora command does not wait for them.
- Three to five songs can show that Echora is bad on my songs. They cannot prove how much better it is.
- While a trial karaoke is made with Echora through the app itself, its making record says "HyperSync". That is known and accepted for now.
- Echora can place backing words over the lead, so its starts are not always in order. That is harmless in this role: the app's aligner keeps the order.
- Known failures to listen for: "oh" and "ah" passages, repeated hooks, and words cut short while the voice still holds.
- The benchmark's scripts for running Echora are in `echora-kara/` here, and are the starting point.
- If it passes, next is time and memory on the server, then the decision to turn it on and give the setting a neutral name.
