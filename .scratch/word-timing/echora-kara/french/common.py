"""The French songs of JamendoLyrics: where things are."""
import csv, os, sys
from pathlib import Path
D = Path(__file__).resolve().parent
os.environ["KARAOKE_BENCH_DIR"] = str(D)
sys.path[:0] = ["/home/remi/projects/karaoke-generator", "/home/remi/projects/karaoke-generator/scripts"]
NAMES = (D / "songs.txt").read_text().split("\n")[:-1]
def reference(n):
    with open(D / "words" / f"{n}.csv", encoding="utf-8") as f:
        return [[float(r["word_start"]), float(r["word_end"])] for r in csv.DictReader(f)]
def texts(n):
    return [s for s in (D / "lyrics" / f"{n}.txt").read_text(encoding="utf-8").split("\n") if s.split()]
