"""instrumental.mp3 and vocals.mp3: what the sing-along player loads, a fraction of the size of the WAVs."""
import numpy as np

from .test_api import wait
from .test_cache import client, made  # noqa: F401  (client is a fixture)
from .test_cleanup import run_out_of_room
from .test_media import needs_ffmpeg
from .test_mix import stems

pytestmark = needs_ffmpeg

SECONDS = 10


def noise(seed):
    """Stereo noise: what compresses worst."""
    return np.random.default_rng(seed).integers(-8000, 8000, (SECONDS * 44100, 2))


def test_the_compressed_tracks_are_made_on_request_and_are_small(client):
    job_id = made(client)
    d = stems(client, job_id, noise(1), noise(2))
    client.get(f"/jobs/{job_id}/player")
    assert not (d / "vocals.mp3").exists()  # nothing is encoded until asked for
    for name in ("instrumental.mp3", "vocals.mp3"):
        r = client.get(f"/jobs/{job_id}/files/{name}")
        assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg"
        assert len(r.content) / SECONDS * 240 < 5_000_000  # 4 minutes of it
    assert not list(d.glob("*.tmp"))


def fetch(client, job_id, name):
    r = client.get(f"/jobs/{job_id}/files/{name}")
    assert r.status_code == 200
    return r.content


def test_the_compressed_tracks_go_with_the_stems_and_are_made_again(client):
    job_id = made(client)
    d = stems(client, job_id, noise(1), noise(2))
    for name in ("instrumental.mp3", "vocals.mp3"):
        fetch(client, job_id, name)
    run_out_of_room(client)
    for name in ("instrumental.mp3", "vocals.mp3"):
        assert not (d / name).exists()
        assert client.get(f"/jobs/{job_id}/files/{name}").status_code == 404
    client.get(f"/jobs/{job_id}/player")  # rebuilds the stems
    wait(client, job_id)
    stems(client, job_id, noise(3), noise(4))  # sounding ones in place of the stand-in's
    for name in ("instrumental.mp3", "vocals.mp3"):
        assert fetch(client, job_id, name)


def test_the_compressed_tracks_do_not_count_as_what_can_never_be_cleared(client):
    job_id = made(client)
    stems(client, job_id, noise(1), noise(2))
    store = client.app.state.store
    kept = store.used() - sum(p.stat().st_size for p in (client.data / "jobs" / job_id).glob("*.wav"))
    fetch(client, job_id, "instrumental.mp3")
    store.max_bytes = kept + 50_000
    assert not store.full()
