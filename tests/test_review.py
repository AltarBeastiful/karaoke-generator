import json
import os
import sys

from karaoke import review


def fake(answer):
    calls = []

    def llm(prompt):
        calls.append(prompt)
        return answer if isinstance(answer, str) else json.dumps(answer)

    llm.calls = calls
    return llm


def test_lyrics_resplit_accepted():
    raw = "Whatever turns you on I'm going where you're going"
    ans = {"lines": [{"text": "Whatever turns you on", "block": 0},
                     {"text": "I'm going where you're going", "block": 0}]}
    text, ch = review.review_lyrics(raw, fake(ans))
    assert text == "Whatever turns you on\nI'm going where you're going\n"
    assert ch and "rejected" not in ch[0]


def test_lyrics_with_changed_words_rejected():
    raw = "red lights and hooters blowing"
    ans = {"lines": [{"text": "red lights and horns blowing", "block": 0}]}
    text, ch = review.review_lyrics(raw, fake(ans))
    assert text == "red lights and hooters blowing\n"
    assert "changed the words" in ch[0]["rejected"]


def test_lyrics_garbage_answer_rejected():
    text, ch = review.review_lyrics("a b c", fake("sorry, I can't"))
    assert text == "a b c\n" and ch[0]["rejected"]


def starts(doc, li):
    return [w["start"] for w in doc["lines"][li]["words"]]


def fix(line, values, why="as sung before"):
    return {"line": line, "starts": values, "why": why}


def test_timing_review_sees_the_whole_song_and_moves_unflagged_words(doc):
    doc["lines"][0]["words"][0]["confidence"] = 0.002
    llm = fake("```json\n" + json.dumps({"lines": [fix(1, [6.3, 6.8, 7.0, 7.5])]}) + "\n```")
    review.review_timing(doc, llm)
    assert starts(doc, 1)[0] == 6.3
    w = doc["lines"][1]["words"][0]
    assert "llm_fixed" in w["flags"]
    assert any(item["line"] == 1 and "llm_fixed" in item["reasons"] for item in doc["review"])
    assert "0.002" in llm.calls[0] and all(ln["words"][-1]["text"] in llm.calls[0] for ln in doc["lines"])


def test_timing_fix_may_move_a_whole_line_far(doc):
    n = len(doc["lines"]) - 1
    doc["pauses"] = []
    before = starts(doc, n)
    review.review_timing(doc, fake({"lines": [fix(n, [s + 3.0 for s in before])]}))
    assert starts(doc, n) == [s + 3.0 for s in before]


def test_timing_fix_never_moves_a_pinned_word(doc):
    w = doc["lines"][1]["words"][0]
    w["checked"] = True
    was = starts(doc, 1)
    llm = fake({"lines": [fix(1, [was[0] - 0.2, was[1] + 0.1, *was[2:]])]})
    review.review_timing(doc, llm)
    assert starts(doc, 1) == [was[0], round(was[1] + 0.1, 3), *was[2:]]
    assert '"pinned"' in llm.calls[0]


def test_timing_fix_refills_held_words_by_the_usual_rule(doc):
    review.review_timing(doc, fake({"lines": [fix(2, [13.2, *starts(doc, 2)[1:]])]}))
    held, fixed = doc["lines"][1]["words"][3], doc["lines"][2]["words"][0]
    assert held["end"] == 8.5  # the pause starts
    assert (fixed["start"], fixed["end"]) == (13.2, 13.5)  # the next word starts


def test_timing_fix_lets_the_word_before_fill_up_to_the_new_start(doc):
    was = starts(doc, 0)
    review.review_timing(doc, fake({"lines": [fix(0, [was[0], 4.8, *was[2:]])]}))
    assert [(w["start"], w["end"]) for w in doc["lines"][0]["words"][:2]] == [(4.0, 4.8), (4.8, 5.0)]


def test_timing_fix_inside_a_pause_or_out_of_order_leaves_the_line(doc):
    before = [starts(doc, i) for i in range(len(doc["lines"]))]
    pause = [fix(2, [11.0, *before[2][1:]])]
    order = [fix(0, [before[0][1], before[0][0], *before[0][2:]])]
    for answer, problem in ((pause, "inside a pause"), (order, "out of order")):
        review.review_timing(doc, fake({"lines": answer}))
        assert [starts(doc, i) for i in range(len(doc["lines"]))] == before
        assert doc["changes"][-1]["rejected"] == problem


def test_timing_fix_malformed_is_recorded(doc):
    before = starts(doc, 0)
    review.review_timing(doc, fake({"lines": [fix(0, [1.0]), fix(99, [1.0]), "nonsense"]}))
    assert starts(doc, 0) == before
    assert len([c for c in doc["changes"] if "malformed" in c.get("rejected", "")]) == 3


def test_command_llm_unwraps_claude_json(tmp_path):
    script = tmp_path / "fake_claude.py"
    script.write_text("import sys, json; sys.stdin.read(); print(json.dumps({'result': '{\"fixes\": []}'}))")
    llm = review.CommandLLM(f"{sys.executable} {script}")
    assert review.extract_json(llm("hi")) == {"fixes": []}


def test_default_command_gives_claude_no_tools_and_saves_no_session(tmp_path, monkeypatch):
    # lyrics are user input, so the model reading them must not be able to act
    claude = tmp_path / "claude"
    claude.write_text(f"#!{sys.executable}\nimport json, sys\nsys.stdin.read()\n"
                      "print(json.dumps({'result': json.dumps(sys.argv[1:])}))\n")
    claude.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("KARAOKE_LLM_CMD", raising=False)

    args = json.loads(review.CommandLLM()("hi"))

    assert "-p" in args and "--no-session-persistence" in args
    assert args[args.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in args  # --tools only covers the built-in ones


def test_lyrics_resplit_that_loses_a_parenthesis_is_rejected():
    raw = "hold on (hold on) to me"
    ans = {"lines": [{"text": "hold on hold on", "block": 0}, {"text": "to me", "block": 0}]}
    text, ch = review.review_lyrics(raw, fake(ans))
    assert text == raw + "\n" and "parentheses" in ch[0]["rejected"]
