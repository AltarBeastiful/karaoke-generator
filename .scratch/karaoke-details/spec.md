# Details of how each karaoke was made

Status: ready-for-agent

## Problem Statement

When a karaoke comes out, I cannot tell how it was made. I do not know which models ran, whether AI was used and what it changed, what it cost, how long it took, or which words are worth a look. Some of this is in the saved files, but I have to read them by hand, and some of it is thrown away.

## Solution

Each entry on the list of karaoke has a small "Details" disclosure, closed by default. Opening it shows what the karaoke was made with and how long each step took, what the AI review changed and what it cost, and what there is still to check. It is meant for me as the owner: plain facts and raw values.

## User Stories

1. As the owner, I want a "Details" disclosure on each karaoke in the list, closed by default, so that the information is there without cluttering the list.
2. As the owner, I want Details on a failed karaoke, so that I can see where it stopped.
3. As the owner, I want Details on a karaoke that is running, so that I can see which steps have finished.
4. As the owner, I want an opened disclosure to stay open while the list updates, so that I can read it during processing.
5. As the owner, I want the song's length and its numbers of words, lines and sections, so that I know what was processed.
6. As the owner, I want the total time it took to make, so that I know what to expect for the next song.
7. As the owner, I want the time of each step (separation, lyrics review, alignment, timing review, render), so that I know what is slow.
8. As the owner, I want to be told when the stems came from the cache, so that a very short separation time does not puzzle me.
9. As the owner, I want the model named for each AI step, so that I know what was used.
10. As the owner, I want AI steps marked as such, so that I can tell them from the deterministic ones.
11. As the owner, I want the options that shaped the video (resolution, guide vocal, break bar), so that I know why it looks and sounds as it does.
12. As the owner, I want the version of the app that made it, so that I can tell whether a later fix applies.
13. As the owner, I want the LLM's model for each review step, so that I know which one judged my lyrics and timings.
14. As the owner, I want the dollar cost of the AI review, per step and in total, when the command reports it, so that I have an idea of what a song costs.
15. As the owner on a subscription, I want the cost labelled "API price", so that I do not read it as a charge.
16. As the owner, I want the tokens in and out of the AI review, so that I can judge its weight on my usage limit.
17. As the owner, I want a review command that reports no model, cost or tokens to work all the same, so that I can use any command.
18. As the owner, I want to see that the lyrics were re-split, with the number of lines before and after, so that I know the AI touched them.
19. As the owner, I want every timing fix listed with its word, old time, new time and the AI's reason, so that I can check it.
20. As the owner, I want every rejected proposal listed with why it was rejected, so that I know what the AI tried.
21. As the owner, I want a skipped or rejected review to say why, so that I can act on it.
22. As the owner, I want a karaoke made without the AI review to say so, so that an empty section is not ambiguous.
23. As the owner, I want the number of flagged words by reason, so that I know what kind of check is needed.
24. As the owner, I want the word the aligner was least sure of, with its time, so that I can check it even when it is not flagged.
25. As the owner, I want the number of words I retimed, so that I know how much the automatic timing needed correcting.
26. As the owner, I want a re-render or a rebuild of the stems to leave the making record as it was, so that it still describes how the karaoke was made.
27. As the owner, I want karaoke made before this feature to show what can be worked out from their saved files, and "not recorded" for the rest, so that nothing is made up.
28. As the owner on a phone, I want Details to fit the screen without sideways scrolling, so that I can read it anywhere.
29. As the owner, I want Details to look like the rest of the list page, so that it does not feel bolted on.
30. As a keyboard or screen reader user, I want the disclosure to be a native one, so that I can open it and hear its state.
31. As the owner, I want Details protected by the same access key as everything else, so that strangers cannot read it.
32. As a command-line user, I want `karaoke make` to save the same making record in the output folder, so that I have it too.

## Implementation Decisions

**Making record.** The pipeline writes one record per karaoke, in its own file beside the timing document, not in the job record (whose start and finish times are overwritten by re-renders and rebuilds) and not in the timing document (which the editor sends back). It holds the app version and, per step: name, duration in seconds, the model if it is an AI step, whether the stems came from the cache, and for LLM steps the model, cost and tokens in and out. It is rewritten after each step, so a failed karaoke keeps the steps that finished. Only a full run writes it; re-render and rebuild do not. A retried or resumed full run starts it afresh.

**LLM usage.** The review command wrapper keeps what Claude Code's JSON answer reports about model, cost and token use, alongside the answer text it already returns. All of it is optional: a command that prints plain text yields none. An error answer that reports a cost is still counted.

**Retimed words.** Each timing save adds to its "user" change record the words whose start moved. Details counts the distinct words across saves. Marking a word as right without moving it does not count. Saves made earlier have no such list and show "not recorded".

**App version.** The git commit when run from a checkout; in a Docker image, a value passed in at build time by the deploy script. Otherwise "unknown".

**API.** A new read-only route, `GET /jobs/{id}/details`, behind the same access key, returns one document: song numbers (from the timing document), the making record or null, the AI changes and skip reason, flagged words counted by reason, the lowest-confidence word among those the aligner could align, and the retimed count. A karaoke without a timing document returns what there is. The list page fetches it when a disclosure is opened, and again if the karaoke has changed since.

**List page design.**

- A native closed disclosure labelled "Details", under the links of each entry.
- One summary line (length, words, lines, sections), then blocks headed "Made in …", "AI review", "To check", then the version. No cards, charts or new colours: the page's dark background and thin dividers.
- Step durations are right-aligned in tabular figures. The yellow accent is used only for the "AI" tag.
- Word times read as in the timing editor (minutes:seconds).
- It fits a phone without sideways scrolling; a long reason wraps.
- Everything that comes from lyrics, titles or the LLM is inserted as text, never as markup.

The agreed layout (numbers made up):

```
▾ Details

  3:42 song · 318 words · 41 lines · 7 sections

  MADE IN 2 min 10 s
  Separate vocals    47 s   htdemucs                       AI
  Review lyrics       9 s   claude-sonnet-5-6 · $0.021     AI
  Align words        21 s   MMS_FA                         AI
  Review timing      14 s   claude-sonnet-5-6 · $0.034     AI
  Render             39 s   1080p · guide vocal off

  AI REVIEW  $0.055 (API price) · 8,412 tokens in, 903 out
  Lyrics re-split: 36 → 41 lines
  2 timing fixes, 1 rejected
    "tonight"  1:04.20 → 1:04.85   starts after the pause
    "again"    2:11.02 → 2:11.40   tail of the previous phrase
    "oh"       rejected: inside a pause

  TO CHECK
  3 flagged: 2 long word, 1 split across pause
  Lowest aligner confidence: "yeah" at 2:48 (0.12)
  Retimed by you: 4 words

  Version 872f549
```

## Testing Decisions

Good tests here go in through what the owner does (make a karaoke, save timing, open the list) and assert on what comes back, not on how the record is built.

- **Main seam: the HTTP API with the real pipeline**, with the two models and ffmpeg's rendering replaced and `KARAOKE_LLM_CMD` pointing at a fake command, as the skipped-review tests already do. Make a karaoke, then assert on its details: steps, models, cost and tokens, changes, a skipped review, a failure part-way, a plain-text command, a later timing save and re-render, and a karaoke with no making record.
- **Browser tests** for the list page, as the existing ones do: Details is closed at first, opens, stays open across a list update, shows "not recorded" for an older karaoke, and does not scroll sideways at phone width.
- The design is also checked by eye on desktop and phone widths.
- One real review is run to confirm the fields Claude Code's JSON answer carries; the fake command copies that shape.

## Out of Scope

- Details on the preview page, in the upload form or in the video.
- Showing details in the command line's output.
- Totals across karaoke (total cost, average time) and charts.
- Working out timings or costs for karaoke made earlier.
- Recording the history of re-renders.
- Whether the lyrics were pasted or found on LRCLIB.

## Further Notes

The LLM review had only been run with a stand-in script when the backlog was last checked, so the shape of the usage fields must be confirmed against a real answer.
