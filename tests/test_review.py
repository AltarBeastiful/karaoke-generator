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


def test_timing_fix_applied_and_checked(doc):
    w = doc["lines"][1]["words"][0]  # "sing" at 6.5
    w["flags"] = ["split_across_pause"]
    doc["review"] = [{"line": 1, "word": 0, "text": "sing", "start": 6.5, "reasons": ["split_across_pause"]}]
    ans = {"fixes": [{"id": "L1W0", "start": 6.3, "why": "after breath"},
                     {"id": "L0W0", "start": 3.0, "why": "not flagged"}]}
    llm = fake("```json\n" + json.dumps(ans) + "\n```")
    review.review_timing(doc, llm)
    assert w["start"] == 6.3 and "llm_fixed" in w["flags"]
    rejected = [c for c in doc["changes"] if "rejected" in c]
    assert rejected and rejected[0]["rejected"] == "word was not flagged"
    assert "L1W0" in llm.calls[0]


def test_timing_fix_refills_held_words_by_the_usual_rule(doc):
    doc["review"] = [{"line": 2, "word": 0, "text": "second", "start": 13.0, "reasons": ["x"]}]
    review.review_timing(doc, fake({"fixes": [{"id": "L2W0", "start": 13.2}]}))
    held, fixed = doc["lines"][1]["words"][3], doc["lines"][2]["words"][0]
    assert held["end"] == 8.5  # the pause starts
    assert (fixed["start"], fixed["end"]) == (13.2, 13.5)  # the next word starts


def test_timing_fix_lets_the_word_before_fill_up_to_the_new_start(doc):
    doc["review"] = [{"line": 0, "word": 1, "text": "there", "start": 4.5, "reasons": ["x"]}]
    review.review_timing(doc, fake({"fixes": [{"id": "L0W1", "start": 4.8}]}))
    assert [(w["start"], w["end"]) for w in doc["lines"][0]["words"][:2]] == [(4.0, 4.8), (4.8, 5.0)]


def test_timing_fix_inside_pause_rejected(doc):
    doc["review"] = [{"line": 2, "word": 0, "text": "second", "start": 13.0, "reasons": ["x"]}]
    review.review_timing(doc, fake({"fixes": [{"id": "L2W0", "start": 11.0}]}))
    assert doc["lines"][2]["words"][0]["start"] == 13.0
    assert doc["changes"][-1]["rejected"] == "inside a pause"


def test_no_flags_no_call(doc):
    llm = fake({"fixes": []})
    review.review_timing(doc, llm)
    assert llm.calls == []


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
