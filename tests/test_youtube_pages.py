"""The two public pages Google asks of an app before it can be published: what it is, and its privacy policy."""
from fastapi.testclient import TestClient

from karaoke.api import create_app

from .youtube_stand_in import Google


def test_anyone_can_read_what_the_app_is_and_its_privacy_policy(tmp_path, monkeypatch):
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    with TestClient(create_app(tmp_path, google=Google())) as client:
        about, privacy = client.get("/about"), client.get("/privacy")
    assert about.status_code == privacy.status_code == 200
    assert 'href="privacy"' in about.text
    for said in ("youtube.upload", "Disconnect", "https://www.youtube.com/t/terms",
                 "https://policies.google.com/privacy", "https://myaccount.google.com/permissions",
                 "Limited Use"):
        assert said in privacy.text
    assert "__CSS__" not in about.text + privacy.text


def test_without_youtube_set_up_there_are_no_such_pages(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        assert client.get("/about").status_code == client.get("/privacy").status_code == 404
