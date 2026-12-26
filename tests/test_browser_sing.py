"""The sing-along player on the preview page, in a real browser."""
import numpy as np
import pytest
import soundfile as sf
from playwright.sync_api import expect

from .test_browser import (  # noqa: F401  (the fixtures)
    box, browser, button, page, phone, preview, serve,
)

RATE = 8000
BACKING, VOICE = 440, 1000  # Hz: the test tones standing for the instrumental and the vocals


def tone(hz, seconds=20.0):
    return (0.3 * np.sin(2 * np.pi * hz * np.arange(int(seconds * RATE)) / RATE)).astype("float32")


def with_tones(app, instrumental=None, vocals=None):
    """Sounding stems in place of the stand-in's silent ones."""
    d = app.store.dir(app.job)
    sf.write(d / "instrumental.wav", tone(BACKING) if instrumental is None else instrumental, RATE)
    sf.write(d / "vocals.wav", tone(VOICE) if vocals is None else vocals, RATE)
    return app


def loaded(page):
    page.wait_for_function("singPlayer.duration > 0")


def volume(page):
    return page.get_by_role("slider", name="Vocals")


def play(page):
    button(page, "Play").click()
    expect(button(page, "Pause")).to_be_visible()


def heard(page, *frequencies):
    """How loud each frequency is in what the player puts out, as the amplitude of a sine."""
    page.wait_for_timeout(250)  # for the analyser to hold only what is playing now
    return page.evaluate("""async frequencies => {
        const {context} = singPlayer.output;
        if (!window.ear) {
            window.ear = context.createAnalyser();
            window.ear.fftSize = 4096;
            singPlayer.output.connect(window.ear);
            await new Promise(done => setTimeout(done, 300));
        }
        const samples = new Float32Array(window.ear.fftSize);
        window.ear.getFloatTimeDomainData(samples);
        return frequencies.map(hz => {
            let re = 0, im = 0, weight = 0;
            samples.forEach((s, i) => {
                const w = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / samples.length);  // Hann
                const a = 2 * Math.PI * hz * i / context.sampleRate;
                re += w * s * Math.cos(a);
                im += w * s * Math.sin(a);
                weight += w;
            });
            return 2 * Math.hypot(re, im) / weight;
        });
    }""", list(frequencies))


def test_the_vocal_slider_starts_at_0_and_changes_what_is_heard(serve, page):
    app = with_tones(serve())
    preview(page, app)
    loaded(page)
    expect(volume(page)).to_have_value("0")
    play(page)
    assert heard(page, BACKING, VOICE) == pytest.approx([0.3, 0.0], abs=0.02)
    volume(page).fill("100")
    assert heard(page, BACKING, VOICE) == pytest.approx([0.3, 0.3], abs=0.02)
    volume(page).fill("50")
    assert heard(page, BACKING, VOICE) == pytest.approx([0.3, 0.15], abs=0.02)
    # it is the singer's ears only: the video's guide vocal is as it was
    assert app.http.get(f"/jobs/{app.job}").json()["options"]["guide_vocal"] == 0.0


def test_the_vocal_volume_is_remembered_for_all_songs(serve, page):
    app = serve()
    preview(page, app)
    volume(page).fill("35")
    other = app.add("other.mp3")
    page.goto(app.player.replace(app.job, other))
    expect(volume(page)).to_have_value("35")


def position(page):
    return page.evaluate("singPlayer.time")


def seek_to(page, t):
    page.get_by_role("slider", name="Position in the song").fill(str(t))


def test_the_tracks_stay_in_step_through_seeking_and_pausing(serve, page):
    # the vocals are the instrumental upside down: together at full volume they are silent, but only in step
    app = with_tones(serve(), vocals=-tone(BACKING))
    preview(page, app)
    loaded(page)
    volume(page).fill("100")
    play(page)
    assert heard(page, BACKING) == pytest.approx([0.0], abs=0.01)
    seek_to(page, 7.3)
    assert heard(page, BACKING) == pytest.approx([0.0], abs=0.01)
    assert 7.5 < position(page) < 9.0
    button(page, "Pause").click()
    stopped = position(page)
    page.wait_for_timeout(300)
    assert position(page) == stopped
    play(page)
    assert heard(page, BACKING) == pytest.approx([0.0], abs=0.01)
    assert position(page) > stopped
    volume(page).fill("0")
    assert heard(page, BACKING) == pytest.approx([0.3], abs=0.02)


def test_seeking_moves_the_lyrics_and_the_song_ends_paused(serve, page):
    app = serve()
    preview(page, app)
    loaded(page)
    seek_to(page, 3.0)
    expect(page.locator(".l").first).to_have_text("hello there my friend")
    expect(page.locator("#sing-time")).to_have_text("0:03 / 0:20")
    seek_to(page, 19.6)
    play(page)
    expect(button(page, "Play")).to_be_visible()  # at the end
    assert position(page) == pytest.approx(20.0, abs=0.01)
    play(page)  # from the start again
    assert position(page) < 2


def test_space_and_arrows_play_and_seek(serve, page):
    preview(page, serve())
    loaded(page)
    page.keyboard.press("Space")
    expect(button(page, "Pause")).to_be_visible()
    page.keyboard.press("Space")
    expect(button(page, "Play")).to_be_visible()
    at = position(page)
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowRight")
    assert position(page) == pytest.approx(at + 4)
    page.keyboard.press("ArrowLeft")
    assert position(page) == pytest.approx(at + 2)
    button(page, "Play").click()  # it has the focus now: Space is still one press, not two
    page.keyboard.press("Space")
    expect(button(page, "Play")).to_be_visible()
    volume(page).focus()  # the arrows are the slider's own there
    at = position(page)
    page.keyboard.press("ArrowRight")
    expect(volume(page)).to_have_value("5")
    assert position(page) == at
    button(page, "Edit timing").focus()  # Space presses it, as before
    page.keyboard.press("Space")
    expect(page.locator("#toggle")).to_have_text("← Back to preview")


def test_the_editor_and_the_player_hand_the_song_over(serve, page):
    preview(page, serve())
    loaded(page)
    seek_to(page, 6.0)
    play(page)
    button(page, "Edit timing").click()
    expect(page.locator("#au")).to_be_visible()
    expect(page.locator("#sing")).to_be_hidden()
    page.wait_for_function("""() => { const au = document.getElementById('au');
        return !au.paused && au.currentTime >= 6 && au.currentTime < 8 && singPlayer.paused; }""")
    page.evaluate("document.getElementById('au').currentTime = 12")
    page.locator("#toggle").click()
    expect(page.locator("#au")).to_be_hidden()
    expect(button(page, "Pause")).to_be_visible()
    assert 12 <= position(page) < 14
    assert page.evaluate("document.getElementById('au').paused")


def test_a_phone_has_the_player_on_screen_clear_of_the_mark_button(serve, phone):
    preview(phone, serve())
    loaded(phone)
    bar = box(phone.locator("#sing"))
    for control in (button(phone, "Play"), phone.get_by_role("slider", name="Position in the song"), volume(phone)):
        b = box(control)
        assert b["left"] >= 0 and b["right"] <= 390 and b["bottom"] <= 844 and b["height"] >= 44
    assert box(volume(phone))["width"] >= 150
    assert box(phone.get_by_role("slider", name="Position in the song"))["width"] >= 150
    assert box(button(phone, "Mark"))["bottom"] <= bar["top"]
    phone.set_viewport_size({"width": 844, "height": 390})  # held sideways
    bar = box(phone.locator("#sing"))
    assert bar["bottom"] <= 390 and box(button(phone, "Mark"))["bottom"] <= bar["top"]


def test_a_track_that_cannot_be_loaded_is_asked_for_again_on_play(serve, page):
    app = serve()
    page.route("**/files/vocals.mp3*", lambda route: route.fulfill(status=500))
    preview(page, app)
    expect(page.locator("#sing-time")).to_have_text("No audio: press Play to retry")
    page.unroute("**/files/vocals.mp3*")
    play(page)
    loaded(page)


def test_the_player_loads_the_compressed_tracks_and_they_are_not_late(serve, page):
    # a click at 5 s in both: an MP3 encoder puts silence before the sound, which must not be heard as lateness
    click = np.zeros(20 * 44100, dtype="float32")
    click[5 * 44100:5 * 44100 + 441] = np.sin(2 * np.pi * 2000 * np.arange(441) / 44100) * 0.8
    app = serve()
    d = app.store.dir(app.job)
    for name in ("instrumental.wav", "vocals.wav"):
        sf.write(d / name, click, 44100)
    asked = []
    page.on("request", lambda r: asked.append(r.url.split("?")[0].rsplit("/", 1)[-1]))
    preview(page, app)
    loaded(page)
    assert sorted(n for n in asked if n.endswith((".wav", ".mp3"))) == ["instrumental.mp3", "vocals.mp3"]
    for name in ("instrumental.mp3", "vocals.mp3"):
        onset, length = page.evaluate("""async name => {
            const r = await fetch(JSON.parse(document.getElementById('config').textContent).tracks
                                  .find(url => url.includes(name)));
            const sound = await singPlayer.output.context.decodeAudioData(await r.arrayBuffer());
            const first = sound.getChannelData(0).findIndex(s => Math.abs(s) > 0.2);
            return [first / sound.sampleRate, sound.duration];
        }""", name)
        assert onset == pytest.approx(5.0, abs=0.005)
        assert length == pytest.approx(20.0, abs=0.005)
