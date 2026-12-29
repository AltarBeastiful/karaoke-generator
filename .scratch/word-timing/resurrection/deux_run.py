"""The hand-timed songs (20 English, 19 French) with deux vocals (separated by deux_modal.py), through the app's own steps.
../venv/bin/python run.py modal|mms|review [song ...]     modal: separation and Echora, asked through the server."""
import copy, io, json, os, shlex, subprocess, sys, time, traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent
sys.path[:0] = ["/home/remi/projects/karaoke-generator", "/home/remi/projects/karaoke-generator/scripts"]
os.environ["KARAOKE_LLM_CMD"] = ('claude -p --output-format json --tools "" --strict-mcp-config '
                                 '--no-session-persistence --model claude-sonnet-5-6')
import soundfile as sf
from karaoke import hypersync, lyrics, review, timing

FRENCH = BENCH / "french-jamendo"
SETS = {"en": BENCH, "fr": FRENCH}
SONGS = [(lang, n) for lang, d in SETS.items() for n in (d / "songs.txt").read_text().split("\n")[:-1]]

# runs in the server's app container, which holds the Modal token: audio in on stdin, the answer out on stdout
THERE = ("import json,sys,modal\n"
         "f=lambda n: modal.Function.from_name('karaoke-separator', n)\n"
         "head=json.loads(sys.stdin.buffer.readline()); audio=sys.stdin.buffer.read()\n"
         "r=f(head['function']).remote(audio, head['arg'])\n"
         "sys.stdout.buffer.write(r['vocals'] if head['function']=='separate' else json.dumps(r).encode())\n")


def ask(function, audio, arg):
    remote = "cd karaoke-generator && docker compose -f deploy/compose.yaml exec -T app python -c " + shlex.quote(THERE)
    sent = json.dumps({"function": function, "arg": arg}).encode() + b"\n" + audio
    r = subprocess.run(["ssh", "second", remote], input=sent, capture_output=True, timeout=1800)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError(r.stderr.decode(errors="replace")[-600:])
    return r.stdout


def lines_of(lang, n):
    return lyrics.parse((SETS[lang] / "lyrics" / f"{n}.txt").read_text(encoding="utf-8"))


def home(lang, n):
    d = HERE / lang / n
    d.mkdir(parents=True, exist_ok=True)
    return d


def flac(path):
    samples, sr = sf.read(path, dtype="int16", always_2d=True)
    packed = io.BytesIO()
    sf.write(packed, samples, sr, format="FLAC", subtype="PCM_16")
    return packed.getvalue()


def modal(lang, n):
    d = home(lang, n)
    voc = d / "vocals.flac"
    if not voc.exists():
        made = (HERE / "out" / f"vocals__{n}.flac").read_bytes()  # from deux_modal.py
        (d / "part").write_bytes(made)
        (d / "part").rename(voc)
    if not (d / "echora.json").exists():
        answer = ask("align_echora", flac(voc), [ln.text for ln in lines_of(lang, n)])
        (d / "echora.json").write_bytes(answer)


def mms(lang, n):
    from karaoke import align, vad
    d = home(lang, n)
    if (d / "mms.json").exists():
        return
    v, sr = sf.read(d / "vocals.flac", dtype="float32")
    lines, pauses = lines_of(lang, n), vad.pauses(v, sr)
    (d / "mms.json").write_text(json.dumps(timing.build(lines, align.align(v, sr, lines, pauses), pauses, len(v) / sr)))


def reviewed(lang, n):
    """What the app makes of it: the review is shown Echora's starts, then words take Echora's ends."""
    d = home(lang, n)
    if (d / "reviewed.json").exists():
        return
    doc = json.loads((d / "mms.json").read_text())
    heard = json.loads((d / "echora.json").read_text())
    llm = review.CommandLLM(timeout=1200)
    made = review.review_timing(copy.deepcopy(doc), llm, hypersync.starts(doc, heard))
    if reason := review.skipped(made["changes"]):
        raise RuntimeError(f"AI review skipped: {reason}")
    made = timing.validate(made)
    hypersync.use_ends(made, heard)
    (d / "review.log").write_text(json.dumps({"changes": made["changes"], "usage": llm.usage}))
    (d / "reviewed.json").write_text(json.dumps([[w["start"], w["end"]] for w in timing.flat_words(made["lines"])]))


def one(step, song):
    began = time.time()
    try:
        step(*song)
        print(f"RESULT {step.__name__} {song[0]} {song[1]} {time.time() - began:.0f}s", flush=True)
    except Exception:
        traceback.print_exc()
        print(f"RESULT FAILED {step.__name__} {song[0]} {song[1]}", flush=True)


if __name__ == "__main__":
    what, only = sys.argv[1], sys.argv[2:]
    step, at_once = {"modal": (modal, 4), "mms": (mms, 1), "review": (reviewed, 3)}[what]
    with ThreadPoolExecutor(at_once) as pool:
        list(pool.map(lambda s: one(step, s), [s for s in SONGS if not only or s[1] in only]))
    print(f"RESULT ALL DONE {what}")
