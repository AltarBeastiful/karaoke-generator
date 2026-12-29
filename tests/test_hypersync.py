import json
import shlex
import sys

from karaoke import hypersync, review, timing


def doc(*words, duration=20.0):
    """A one-line timing document from (text, start, end)."""
    return {"duration": duration, "changes": [],
            "lines": [{"words": [{"text": t, "start": s, "end": e} for t, s, e in words]}]}


def heard(*words):
    """HyperSync's answer for one line, from (text, start, end)."""
    return {"lines": [{"words": [{"text": t, "start": s, "end": e, "skipped": False} for t, s, e in words]}]}


def times(d):
    return [(w["start"], w["end"]) for ln in d["lines"] for w in ln["words"]]


def test_a_word_takes_the_end_heard_where_the_starts_agree():
    d = doc(("Mais", 1.0, 3.0), ("oui", 3.0, 4.0))
    hypersync.use_ends(d, heard(("Mais", 1.2, 1.6), ("oui", 3.1, 3.5)))
    assert times(d) == [(1.0, 1.6), (3.0, 3.5)]


def test_a_word_started_elsewhere_keeps_its_end():
    d = doc(("Mais", 1.0, 3.0), ("oui", 3.0, 4.0))
    hypersync.use_ends(d, heard(("Mais", 2.0, 2.4), ("oui", 3.0, 3.5)))
    assert times(d) == [(1.0, 3.0), (3.0, 3.5)]


def test_an_end_never_passes_the_next_word_nor_comes_before_its_own_start():
    d = doc(("a", 1.0, 1.5), ("b", 2.0, 2.5), ("c", 2.5, 3.0))
    hypersync.use_ends(d, heard(("a", 1.0, 2.9), ("b", 1.8, 1.9), ("c", 2.5, 99.0)))
    assert times(d) == [(1.0, 2.0), (2.0, 2.12), (2.5, 20.0)]


def test_words_are_matched_by_their_letters_and_bare_punctuation_is_left():
    d = doc(("l'bonheur,", 1.0, 3.0), ("?", 3.0, 3.2))
    hypersync.use_ends(d, heard(("l", 1.0, 1.1), ("bonheur", 1.1, 2.0)))
    assert times(d) == [(1.0, 2.0), (3.0, 3.2)]


def test_its_starts_are_given_word_for_word():
    d = doc(("l'bonheur,", 1.0, 3.0), ("?", 3.0, 3.2))
    assert hypersync.starts(d, heard(("l", 1.5, 1.6), ("bonheur", 1.6, 2.0))) == [1.5, None]


def listen(d, tmp_path, code):
    script = tmp_path / "hs.py"
    script.write_text(code)
    return hypersync.listen(d, tmp_path / "song.wav", ["Mais"], shlex.join([sys.executable, str(script)]))


def test_the_command_is_asked_and_its_last_line_read(tmp_path):
    answer = heard(("Mais", 1.0, 1.5))
    code = f"import json, sys\njson.load(sys.stdin)\nprint('loading...')\nprint({json.dumps(answer)!r})\n"
    assert listen(doc(("Mais", 1.0, 3.0)), tmp_path, code) == (answer, None)


def test_a_command_that_fails_says_why(tmp_path):
    got, why = listen(doc(("Mais", 1.0, 3.0)), tmp_path, "raise SystemExit(3)")
    assert got is None and "exit status 3" in why


def test_an_answer_about_other_words_is_refused(tmp_path):
    code = f"print({json.dumps(heard(('Puis', 1.0, 1.5)))!r})"
    got, why = listen(doc(("Mais", 1.0, 3.0)), tmp_path, code)
    assert got is None and "other words" in why


def test_the_review_is_shown_the_second_start_only_where_it_differs():
    d = {"duration": 20.0, "changes": [], "pauses": [],
         "lines": [{"words": [{"text": "a", "start": 1.0, "end": 2.0, "flags": []},
                              {"text": "b", "start": 2.0, "end": 3.0, "flags": []}]}]}
    asked = []

    def llm(prompt):
        asked.append(prompt)
        return '{"lines": []}'

    review.review_timing(d, llm, [1.1, 2.9])
    assert '["a", 1.0, null]' in asked[0] and '["b", 2.0, null, {"second": 2.9}]' in asked[0]
    review.review_timing(d, llm)
    assert "Other aligners" in asked[0] and "Other aligners" not in asked[1]


def test_a_word_echora_starts_elsewhere_is_flagged_for_review_and_keeps_its_times():
    d = doc(("Mais", 1.0, 1.5), ("oui", 3.0, 3.5), ("?", 4.0, 4.1))
    for w in d["lines"][0]["words"]:
        w["flags"] = []
    assert hypersync.flag_disagreements(d, heard(("Mais", 1.2, 1.6), ("oui", 3.4, 3.8))) == 1
    assert [w["flags"] for w in d["lines"][0]["words"]] == [[], ["aligners_differ"], []]
    assert times(d) == [(1.0, 1.5), (3.0, 3.5), (4.0, 4.1)]
    assert [(r["text"], r["reasons"]) for r in timing.review_list(d["lines"])] == [("oui", ["aligners_differ"])]


def test_a_word_a_person_confirmed_is_not_flagged():
    d = doc(("oui", 3.0, 3.5))
    d["lines"][0]["words"][0].update(flags=[], checked=True)
    assert hypersync.flag_disagreements(d, heard(("oui", 4.0, 4.4))) == 0
