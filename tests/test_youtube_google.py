"""The real module's side of the consent flow, with Google's token address answered here. No test reaches Google."""
import base64
import hashlib
import json
from urllib.parse import parse_qs, urlsplit

import pytest
import requests

from karaoke import youtube

CALLBACK = "http://localhost:8000/youtube/callback"


@pytest.fixture
def token_address(monkeypatch):
    """What was sent to Google for a token, answered with `token_address.answer`."""
    class Address:
        sent = []
        answer = {"access_token": "a", "refresh_token": "r", "token_type": "Bearer", "expires_in": 3599,
                  "scope": "https://www.googleapis.com/auth/youtube.upload"}

    def request(session, method, url, data=None, **_):
        Address.sent.append((method, url, dict(data)))
        r = requests.Response()
        r.status_code, r._content = 200, json.dumps(Address.answer).encode()
        r.headers["Content-Type"] = "application/json"
        r.request = requests.Request(method, url).prepare()
        return r

    monkeypatch.setattr(requests.Session, "request", request)
    return Address


def consent():
    url, verifier = youtube.Google("the-id", "the-secret").consent(CALLBACK, "the-state")
    at = urlsplit(url)
    assert (at.scheme, at.netloc) == ("https", "accounts.google.com")
    return {k: v[0] for k, v in parse_qs(at.query).items()}, verifier


def test_the_consent_address_asks_to_upload_only_and_for_a_refresh_token():
    asked, _ = consent()
    assert asked["client_id"] == "the-id"
    assert asked["redirect_uri"] == CALLBACK
    assert asked["scope"] == "https://www.googleapis.com/auth/youtube.upload"
    assert (asked["access_type"], asked["prompt"], asked["state"]) == ("offline", "consent", "the-state")


def test_the_code_is_exchanged_with_the_proof_the_consent_address_announced(token_address):
    asked, verifier = consent()
    assert youtube.Google("the-id", "the-secret").exchange(CALLBACK, "the-code", verifier) == "r"
    (method, url, sent), = token_address.sent
    assert (method, url) == ("POST", "https://oauth2.googleapis.com/token")
    assert (sent["code"], sent["redirect_uri"]) == ("the-code", CALLBACK)
    # PKCE: Google checks the verifier against the challenge, else invalid_grant
    digest = hashlib.sha256(sent["code_verifier"].encode()).digest()
    assert base64.urlsafe_b64encode(digest).decode().rstrip("=") == asked["code_challenge"]


def test_an_answer_without_a_refresh_token_is_no_connection(token_address):
    del token_address.answer["refresh_token"]
    _, verifier = consent()
    with pytest.raises(RuntimeError, match="no refresh token"):
        youtube.Google("the-id", "the-secret").exchange(CALLBACK, "the-code", verifier)
