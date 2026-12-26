# Karaoke generator

Turns a song and its lyrics into a karaoke video. These are the words for what the singer sees on screen and when.

## Language

**Karaoke**:
One song and everything made from it, ending in its video. It exists from the moment the song is uploaded, even before there is a video or if making it fails.
_Avoid_: Job (that is one run of processing), project

**Making record**:
How one karaoke was made: the app version and each step's time, model and cost. A full run writes it and separating again replaces its separation step; re-rendering leaves it as it was.
_Avoid_: Log, history

**Timing history**:
The timing of a karaoke as it was before its first save and as it was after every save, kept with the karaoke. Only a person's save adds to it.
_Avoid_: Revisions, backups, undo history (that is what Ctrl Z steps through), history alone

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

**Run-up bar**:
The short bar that slides to the start of a line after a silence, touches its first letter as that word starts, then shrinks into it.
_Avoid_: Slide-in, cursor, arrow

**Break bar**:
A bar that fills during a long break, alone on screen, and is full as the lyrics come back.
_Avoid_: Progress bar (that was the removed full-song bar)

**Flagged word**:
A word whose timing a person should check. It stops being flagged once someone has retimed it or confirmed it is right. Moving a whole line retimes all its words but only its first stops being flagged.
_Avoid_: Error, wrong word (it may well be right)

**Pinned word**:
A word whose start a person has placed on purpose, by tapping it or sending it to the playhead, or has confirmed as right, or had the AI fix after marking it. Moving it by dragging or nudging does not pin it. Aligning the lyrics again leaves it where it is and places the other words around it.
_Avoid_: Anchor, locked word, checked word

**Marked word**:
A word a person wants to look at again, marked while listening or while editing. The mark is kept with the karaoke. It stays marked until they unmark it, or move, pin or have the AI fix it and save. Only a person marks one, whereas a flagged word is the app's own doubt.
_Avoid_: Flagged word, wrong word (it may turn out to be right)

**Re-time**:
One run that moves many words at once: aligning the lyrics again, or having the AI fix the marked words.
_Avoid_: Realign (that is only the first of the two)

**Version**:
One of the three timings of a line that can be compared after a re-time: Saved (as last saved), Mine (just before the re-time) and Re-timed (as the re-time left it).
_Avoid_: Before and after (there are three), revision

**Upload version**:
One of the videos a karaoke can be uploaded to YouTube as, each its own video there: Karaoke (instrumental only) and With vocals (the vocals at full volume).
Plain "version" is fine where the upload is clearly meant, as in the upload dialog, the API and its messages.
_Avoid_: "Version" alone where it could be read as one of the three timings compared, track, variant

**Unsaved change**:
A word that was added or removed, or whose text, timing, or whether it was confirmed as right differs from what was last saved. A word counts once, however many times it was edited. When no word has changed, the same words divided otherwise into lines or sections count as one.
_Avoid_: Edit (that is one action, the thing undo takes back), pending save

**Instrumental label**:
The "♪ instrumental ♪" text shown during a long break between two sections.

**Separation model**:
The model that splits a song into vocals and instrumental, chosen for each karaoke.
_Avoid_: Engine (that is the code that runs a model)

**Instrumental**:
The song with all the singing removed, backing vocals included.
_Avoid_: Karaoke track (that is the whole karaoke), backing track

**Vocals**:
All the singing taken out of the song, lead and backing together.
_Avoid_: Voice, lead vocal (backing vocals are part of it)

**Lead vocals**:
The main singing: what the singer of the karaoke takes over.

**Backing vocals**:
The vocals without the lead vocals: harmonies, choirs and answers.
_Avoid_: Choir, backing track (that is not singing alone)

**Sing-along player**:
The browser page where a finished karaoke is sung: lyrics on screen over the instrumental, with the vocals as loud as the singer chooses.
_Avoid_: Preview (its old name)

**Key**:
How many semitones a karaoke is shifted from the original song, from −6 to +6, 0 being the original. It is kept with the karaoke.
_Avoid_: Pitch, tone, transpose (that is the act of changing it), key names such as "A minor"

**Queue**:
The karaoke waiting for the server to process them, in the order they will run. The one being processed is no longer in it.
