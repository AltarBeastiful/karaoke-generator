# Karaoke generator

Turns a song and its lyrics into a karaoke video. These are the words for what the singer sees on screen and when.

## Language

**Karaoke**:
One song and everything made from it, ending in its video. It exists from the moment the song is uploaded, even before there is a video or if making it fails.
_Avoid_: Job (that is one run of processing), project

**Making record**:
How one karaoke was made: the app version and each step's time, model and cost. Only a full run writes it, so re-rendering leaves it as it was.
_Avoid_: Log, history

**Section**:
A run of lyric lines sung together, set apart by a block in the lyrics or a long silence.
_Avoid_: Block (that is the grouping in the uploaded lyrics), verse

**Break**:
The silence before a section: the intro, or the gap between two sections. A silence inside a section and the outro are not breaks.
_Avoid_: Gap, pause (that is any quiet stretch in the vocal track)

**Pair**:
Two lines shown together and read top then bottom.

**Lead-in**:
The time a section's first lines are on screen before singing starts.

**Countdown**:
The dots above a line that vanish one by one until its first word. It can follow any long silence, not only a break.

**Run-up bar**:
The short bar that grows towards the start of a line after a silence and touches its first letter as that word starts.
_Avoid_: Slide-in (it was a moving block), cursor, arrow

**Break bar**:
A bar that fills during a break and is full when singing starts.
_Avoid_: Progress bar (that was the removed full-song bar)

**Flagged word**:
A word whose timing a person should check. It stops being flagged once someone has retimed it or confirmed it is right.
_Avoid_: Error, wrong word (it may well be right)

**Instrumental label**:
The "♪ instrumental ♪" text shown during a long break between two sections.
