"""mix.wav: vocals and instrumental as one track, so the editor has nothing to keep in step."""
import numpy as np
import soundfile as sf

from .test_cache import client, made  # noqa: F401  (client is a fixture)
from .test_cleanup import clean_up


def stems(client, job_id, instrumental, vocals):
    d = client.data / "jobs" / job_id
    for name, samples in (("instrumental.wav", instrumental), ("vocals.wav", vocals)):
        (d / name).unlink()  # a link into the cache: replace it, as separation does
        sf.write(d / name, np.array(samples, dtype="int16"), 44100, subtype="PCM_16")
    return d


def fetch(client, job_id, tmp_path):
    r = client.get(f"/jobs/{job_id}/files/mix.wav")
    assert r.status_code == 200
    (tmp_path / "got.wav").write_bytes(r.content)
    return sf.read(tmp_path / "got.wav", dtype="int16", always_2d=True)


def test_the_mix_is_the_two_stems_added_and_clipped(client, tmp_path):
    job_id = made(client)
    # longer than one read, so that joining the blocks is covered
    n = 200_000
    d = stems(client, job_id, [[100, -100]] * n + [[30000, -30000]], [[5, -7]] * n + [[30000, -30000]])
    samples, rate = fetch(client, job_id, tmp_path)
    assert rate == 44100 and len(samples) == n + 1
    assert (samples[:n] == [105, -107]).all()
    assert samples[n].tolist() == [32767, -32768]
    assert not list(d.glob("*.tmp"))


def test_the_mix_goes_with_the_stems_and_does_not_count_as_one(client, tmp_path):
    job_id = made(client)
    d = stems(client, job_id, [[1, 1]], [[2, 2]])
    client.get(f"/jobs/{job_id}/player")
    assert client.stubs.rebuilds == 0  # no mix yet is not a reason to separate again
    fetch(client, job_id, tmp_path)
    clean_up(client, days_later=30.1)
    assert not (d / "mix.wav").exists()
    assert client.get(f"/jobs/{job_id}/files/mix.wav").status_code == 404


def test_no_mix_without_stems(client):
    job_id = made(client)
    (client.data / "jobs" / job_id / "vocals.wav").unlink()
    assert client.get(f"/jobs/{job_id}/files/mix.wav").status_code == 404
