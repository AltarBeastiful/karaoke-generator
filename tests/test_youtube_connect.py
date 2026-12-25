"""Connecting and disconnecting the YouTube channel, through the HTTP API with a stand-in for Google."""
import stat
import time
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from karaoke.api import create_app

from .youtube_stand_in import TOKEN, Google

KEY = {"X-API-Key": "s3cret"}


@pytest.fixture
def google():
    return Google()


@pytest.fixture
def serve(tmp_path, monkeypatch):
    """A new app on the same data folder each time it is called, as after a restart."""
    monkeypatch.setenv("KARAOKE_API_KEY", "s3cret")
    clients = []

    def serve(google=None):
        clients.append(TestClient(create_app(tmp_path, youtube=google)))
        return clients[-1].__enter__()

    yield serve
    for c in clients:
        c.__exit__(None, None, None)


def status(client):
    return client.get("/youtube", headers=KEY).json()


def connect(client):
    """Press Connect: the address to go to, and the state Google would bring back."""
    r = client.post("/youtube/connect", headers=KEY)
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    return url, parse_qs(urlsplit(url).query)["state"][0]


def back(client, **params):
    """Google sends the browser back, without the key. Returns how it says it went, on the list."""
    r = client.get("/youtube/callback", params=params, follow_redirects=False)
    assert r.status_code == 303, r.text
    to = urlsplit(r.headers["location"])
    assert to.path == "../list" and not to.netloc
    return parse_qs(to.query)["youtube"][0]


def test_without_credentials_nothing_is_set_up_and_the_routes_refuse(serve):
    client = serve()
    assert status(client) == {"available": False, "connected": False}
    for r in (client.post("/youtube/connect", headers=KEY), client.delete("/youtube", headers=KEY),
              client.get("/youtube/callback", params={"state": "x", "code": "y"}, follow_redirects=False)):
        assert r.status_code == 409
        assert "not set up" in r.json()["detail"]


@pytest.mark.parametrize("name", ["KARAOKE_YOUTUBE_CLIENT_ID", "KARAOKE_YOUTUBE_CLIENT_SECRET"])
def test_one_of_the_two_variables_is_not_enough(serve, monkeypatch, name):
    monkeypatch.setenv(name, "something")
    assert status(serve())["available"] is False


def test_both_variables_set_it_up(serve, monkeypatch):
    monkeypatch.setenv("KARAOKE_YOUTUBE_CLIENT_ID", "id")
    monkeypatch.setenv("KARAOKE_YOUTUBE_CLIENT_SECRET", "secret")
    assert status(serve()) == {"available": True, "connected": False}


def test_connecting_the_channel_which_outlasts_a_restart(serve, google, tmp_path):
    client = serve(google)
    url, state = connect(client)
    assert url.startswith("https://accounts.google.test/consent")
    assert google.asked["redirect_uri"] == "http://testserver/youtube/callback"
    assert back(client, state=state, code="the-code") == "connected"
    assert google.exchanged == ["the-code"]
    assert status(client) == {"available": True, "connected": True}
    assert status(serve(google)) == {"available": True, "connected": True}


def test_disconnecting_deletes_the_token(serve, google, tmp_path):
    client = serve(google)
    back(client, state=connect(client)[1], code="c")
    r = client.delete("/youtube", headers=KEY)
    assert r.json() == {"available": True, "connected": False}
    assert not [p for p in tmp_path.rglob("*") if p.is_file() and TOKEN.encode() in p.read_bytes()]
    assert status(serve(google))["connected"] is False
    assert client.delete("/youtube", headers=KEY).status_code == 200  # nothing left to remove


def test_status_connect_and_disconnect_need_the_key(serve, google):
    client = serve(google)
    back(client, state=connect(client)[1], code="c")
    client.cookies.clear()  # which would stand for the key
    assert client.get("/youtube").status_code == 401
    assert client.post("/youtube/connect").status_code == 401
    assert client.delete("/youtube").status_code == 401
    assert status(client)["connected"] is True


def test_a_state_nobody_asked_for_connects_nothing(serve, google):
    client = serve(google)
    connect(client)
    assert back(client, state="made-up", code="c") == "expired"
    assert back(client, code="c") == "expired"
    assert google.exchanged == []
    assert status(client)["connected"] is False


@pytest.mark.parametrize("first", [{"code": "c"}, {"error": "access_denied"}])
def test_a_state_works_once(serve, google, first):
    client = serve(google)
    state = connect(client)[1]
    back(client, state=state, **first)
    client.delete("/youtube", headers=KEY)
    assert back(client, state=state, code="again") == "expired"
    assert "again" not in google.exchanged
    assert status(client)["connected"] is False


@pytest.mark.parametrize("minutes, outcome", [(9, "connected"), (11, "expired")])
def test_a_state_lasts_ten_minutes(serve, google, monkeypatch, minutes, outcome):
    client = serve(google)
    state = connect(client)[1]
    later, real = minutes * 60, time.monotonic
    monkeypatch.setattr(time, "monotonic", lambda: real() + later)
    assert back(client, state=state, code="c") == outcome


@pytest.mark.parametrize("error, outcome", [("access_denied", "refused"), ("server_error", "failed")])
def test_refusing_on_googles_page_connects_nothing(serve, google, error, outcome):
    client = serve(google)
    assert back(client, state=connect(client)[1], error=error) == outcome
    assert google.exchanged == []
    assert status(client)["connected"] is False


def test_an_exchange_google_turns_down_connects_nothing(serve, google):
    google.refuse = RuntimeError("invalid_grant " + TOKEN)
    client = serve(google)
    assert back(client, state=connect(client)[1], code="c") == "failed"
    assert status(client)["connected"] is False


def test_the_token_is_for_the_apps_user_only_and_never_told(serve, google, tmp_path, caplog):
    client = serve(google)
    state = connect(client)[1]
    replies = [client.get("/youtube/callback", params={"state": state, "code": "c"}, follow_redirects=False),
               client.get("/youtube", headers=KEY), client.get("/jobs", headers=KEY)]
    (stored,) = [p for p in tmp_path.rglob("*") if p.is_file() and TOKEN.encode() in p.read_bytes()]
    assert stat.S_IMODE(stored.stat().st_mode) == 0o600
    for r in replies:
        assert TOKEN not in r.text + str(r.headers)
    assert TOKEN not in caplog.text
