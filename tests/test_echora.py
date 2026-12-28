"""The Echora command, run as the app runs a second aligner, with a stand-in for the Echora program."""
import json
import os
import shlex
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from karaoke import hypersync, lyrics

COMMAND = Path(__file__).resolve().parents[1] / "karaoke" / "aligners" / "echora_align.py"

# Reads the lyrics Echora is given and answers with the syllables SAID for each line of it.
STAND_IN = """#!{python}
import argparse, json, pathlib
p = argparse.ArgumentParser()
p.add_argument("--path_io", type=pathlib.Path)
p.add_argument("--input_audio")
p.add_argument("--input_text")
p.add_argument("--lang", default="auto")
a = p.parse_known_args()[0]
said = json.loads({said!r})
lines = (a.path_io / a.input_text).read_text(encoding="utf-8").splitlines()
print("Loading files...")
{extra}
answer = [{{"tokens": [dict(text=t, start_ms=s, end_ms=e + 400, acoustic_start_ms=s, acoustic_end_ms=e)
                       for t, s, e in said[line]]}} for line in lines]
(a.path_io / "o.alignment.json").write_text(json.dumps(
    {{"alignment": {{"lines": answer}}, "diagnostics": {{"normalization_language": lang}}}}))
print("Success!")
"""


@pytest.fixture
def echora(tmp_path, monkeypatch):
    """Ask for a song's words. `said` is what Echora hears for each line it can be given; any other line fails it."""
    for name in ("ECHORA_MODEL", "ECHORA_MUQ_MODEL"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "model.safetensors").touch()
        monkeypatch.setenv(name, str(folder))
    monkeypatch.delenv("ECHORA_LANG", raising=False)
    (tmp_path / "tmp").mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))

    def ask(text, said, extra="lang = a.lang if a.lang != 'auto' else 'fr'"):
        program = tmp_path / "echora-kara-align"
        program.write_text(STAND_IN.format(python=sys.executable, said=json.dumps(said), extra=extra),
                           encoding="utf-8")
        program.chmod(0o755)
        monkeypatch.setenv("ECHORA_ALIGN", str(program))
        return run(text, tmp_path)

    return ask


def sing(tmp_path, *loudness):
    """The vocals: a tone, from (seconds, how loud)."""
    level = np.concatenate([np.full(round(s * 16000), loud) for s, loud in loudness])
    sf.write(tmp_path / "vocals.wav", level * np.sin(np.arange(len(level)) * .2), 16000)


def run(text, tmp_path):
    if not (tmp_path / "vocals.wav").exists():
        sing(tmp_path, (5, 0))
    lines = lyrics.parse(text)
    doc = {"duration": 60.0, "lines": [{"words": [{"text": w.text, "start": 0.0, "end": 1.0} for w in ln.words]}
                                       for ln in lines]}
    return hypersync.listen(doc, tmp_path / "vocals.wav", [ln.text for ln in lines],
                            shlex.join([sys.executable, str(COMMAND)]))


def words(heard):
    return [(w["text"], None if w["skipped"] else (w["start"], w["end"])) for ln in heard["lines"] for w in ln["words"]]


def test_a_word_goes_from_its_first_syllable_to_the_acoustic_end_of_its_last(echora):
    heard, why = echora("content toi", {"content toi": [["con", 1000, 1200], ["tent", 1200, 1650], ["toi", 2000, 2500]]})
    assert why is None
    assert words(heard) == [("content", (1.0, 1.65)), ("toi", (2.0, 2.5))]


def test_words_come_back_with_the_spelling_of_the_lyrics(echora):
    heard, why = echora("L’ÉTÉ, j't'ai dit", {"L’ÉTÉ, j't'ai dit": [
        ["L’É", 1000, 1100], ["TÉ", 1100, 1400], ["j't'ai", 1500, 1700], ["dit", 1700, 2000]]})
    assert why is None
    assert words(heard) == [("L’ÉTÉ,", (1.0, 1.4)), ("j't'ai", (1.5, 1.7)), ("dit", (1.7, 2.0))]


def test_a_word_echora_gives_no_syllable_is_left_to_the_apps_aligner(echora):
    heard, why = echora("Mais ? oui", {"Mais ? oui": [["Mais", 1000, 1200], ["oui", 2000, 2500]]})
    assert why is None
    assert words(heard) == [("Mais", (1.0, 1.2)), ("?", None), ("oui", (2.0, 2.5))]


def test_a_line_with_nothing_to_pronounce_is_not_sent(echora):
    heard, why = echora("Mais\n♪ ♪\noui", {"Mais": [["Mais", 1000, 1200]], "oui": [["oui", 2000, 2500]]})
    assert why is None
    assert words(heard) == [("Mais", (1.0, 1.2)), ("♪", None), ("♪", None), ("oui", (2.0, 2.5))]


def test_brackets_that_echora_reads_as_its_own_marks_are_not_sent(echora):
    heard, why = echora("{oh} oui", {"oh oui": [["oh", 1000, 1200], ["oui", 2000, 2500]]})
    assert why is None
    assert words(heard) == [("{oh}", (1.0, 1.2)), ("oui", (2.0, 2.5))]


def test_a_syllable_that_is_not_in_the_line_loses_only_its_word(echora):
    heard, why = echora("Mais oui", {"Mais oui": [["Mes", 1000, 1200], ["oui", 2000, 2500]]})
    assert why is None
    assert words(heard) == [("Mais", None), ("oui", (2.0, 2.5))]


MAIS = {"Mais": [["Mais", 1000, 1200]]}


def test_when_echora_fails_the_reason_it_gave_is_told(echora):
    heard, why = echora("Mais", MAIS, "raise SystemExit('espeak-ng is unavailable')")
    assert heard is None and why.endswith("Echora failed: espeak-ng is unavailable")


def test_a_song_of_which_echora_times_no_word_is_a_failure(echora):
    heard, why = echora("Mais", {"Mais": []})
    assert heard is None and "no word" in why


@pytest.mark.parametrize("name", ["ECHORA_MODEL", "ECHORA_MUQ_MODEL"])
def test_a_missing_model_is_named(echora, monkeypatch, tmp_path, name):
    monkeypatch.setenv(name, str(tmp_path / "nowhere"))
    heard, why = echora("Mais", MAIS)
    assert heard is None and name in why and "nowhere" in why
    monkeypatch.delenv(name)
    heard, why = echora("Mais", MAIS)
    assert heard is None and name in why


def test_a_missing_program_is_named(echora, monkeypatch, tmp_path):
    echora("Mais", MAIS)
    monkeypatch.setenv("ECHORA_ALIGN", str(tmp_path / "nowhere"))
    heard, why = run("Mais", tmp_path)
    assert heard is None and "ECHORA_ALIGN" in why and "nowhere" in why


def test_lyrics_in_neither_language_are_refused_until_one_is_forced(echora, monkeypatch):
    undetected = "lang = a.lang"  # what Echora notes when it recognised none
    heard, why = echora("Mais", MAIS, undetected)
    assert heard is None and "ECHORA_LANG" in why
    monkeypatch.setenv("ECHORA_LANG", "fr")
    heard, why = echora("Mais", MAIS, undetected)
    assert why is None and words(heard) == [("Mais", (1.0, 1.2))]


def test_a_forced_language_echora_was_not_tried_on_is_refused(echora, monkeypatch):
    monkeypatch.setenv("ECHORA_LANG", "french")
    heard, why = echora("Mais", MAIS)
    assert heard is None and "ECHORA_LANG" in why


@pytest.mark.parametrize("extra", ["lang = 'fr'", "raise SystemExit(1)"])
def test_no_working_file_is_left_behind(echora, tmp_path, extra):
    echora("Mais", MAIS, extra)
    assert list((tmp_path / "tmp").iterdir()) == []


@pytest.mark.parametrize("extra", [  # the ends of what it says
    "raise SystemExit('RuntimeError: label rules v3 need fastText lid.176.ftz: set ECHORA_KARA_LID_MODEL')",
    "raise SystemExit(chr(10).join(['>>> nltk.download(' + repr('cmudict') + ')', chr(27) + '[0m', '*' * 70]))"])
def test_missing_dictionaries_are_told_with_what_installs_them(echora, extra):
    heard, why = echora("Mais", MAIS, extra)
    assert heard is None and "fetch_resources.sh" in why


def test_what_a_killed_run_left_is_removed_by_a_later_one(echora, tmp_path):
    old, running = tmp_path / "tmp" / "karaoke-echora-old", tmp_path / "tmp" / "karaoke-echora-running"
    old.mkdir()
    running.mkdir()
    os.utime(old, (0, 0))
    echora("Mais", MAIS)
    assert list((tmp_path / "tmp").iterdir()) == [running]


def test_a_word_cut_short_goes_on_while_the_voice_stays_loud(echora, tmp_path):
    sing(tmp_path, (1, 0), (.6, .5), (.4, .1), (3, 0))
    heard, why = echora("Mais", MAIS)
    assert why is None
    (_, (start, end)), = words(heard)
    assert start == 1.0 and end == pytest.approx(1.6, abs=.03)


def test_a_word_is_lengthened_by_a_second_at_most(echora, tmp_path):
    sing(tmp_path, (1, 0), (4, .5))
    heard, _ = echora("Mais", MAIS)
    assert words(heard) == [("Mais", (1.0, 2.2))]
