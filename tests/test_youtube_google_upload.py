"""The real module's upload, with Google's addresses answered here. No test reaches Google."""
import json

import httplib2
import pytest

from karaoke import youtube

SIZE = youtube.CHUNK + 1000  # two chunks


@pytest.fixture
def answers(monkeypatch):
    """What was sent to Google, answered as it would. Set `token` or `insert` to (status, body) to refuse."""
    class Answers:
        sent = []  # (method, address, headers, body)
        token = (200, {"access_token": "a", "token_type": "Bearer", "expires_in": 3599})
        insert = (200, {})

    def request(self, uri, method="GET", body=None, headers=None, **_):
        body = body.read() if hasattr(body, "read") else body
        Answers.sent.append((method, uri, dict(headers or {}), body))
        said = {}
        if "oauth2.googleapis.com" in uri:
            status, answer = Answers.token
        elif method == "POST":
            status, answer = Answers.insert
            said["location"] = "https://upload.test/session"
        elif headers["Content-Range"].startswith("bytes 0-"):
            status, answer, said["range"] = 308, {}, f"bytes=0-{youtube.CHUNK - 1}"
        else:
            status, answer = 200, {"id": "the-video"}
        return httplib2.Response({"status": status, "content-type": "application/json", **said}), \
            json.dumps(answer).encode()

    monkeypatch.setattr(httplib2.Http, "request", request)
    return Answers


@pytest.fixture
def video(tmp_path):
    p = tmp_path / "karaoke.mp4"
    p.write_bytes(b"v" * SIZE)
    return p


def upload(video, progress=lambda done: None):
    return youtube.Google("the-id", "the-secret").upload("the-token", video, "A title", "Words", "private", progress)


def test_the_video_is_sent_in_chunks_as_music_not_made_for_kids(answers, video):
    done = []
    assert upload(video, done.append) == "https://youtu.be/the-video"
    token, start, *chunks = answers.sent
    assert "refresh_token=the-token" in str(token[3])
    assert "part=snippet%2Cstatus" in start[1] and "uploadType=resumable" in start[1]
    assert json.loads(start[3]) == {
        "snippet": {"title": "A title", "description": "Words", "categoryId": "10"},
        "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}
    assert [len(c[3]) for c in chunks] == [youtube.CHUNK, 1000]
    assert done == [youtube.CHUNK / SIZE]  # nothing is told once YouTube has it all


def test_giving_up_between_two_chunks_sends_no_more(answers, video):
    class Cancelled(BaseException):
        pass

    def give_up(done):
        raise Cancelled

    with pytest.raises(Cancelled):
        upload(video, give_up)
    assert len(answers.sent) == 3


@pytest.mark.parametrize("refusal, says", [
    ({"insert": (403, {"error": {"errors": [{"reason": "quotaExceeded"}]}})}, "daily limit"),
    ({"token": (400, {"error": "invalid_grant", "error_description": "revoked"})}, "no longer accepts"),
])
def test_what_google_refuses_with_is_understood(answers, video, tmp_path, refusal, says):
    for name, answer in refusal.items():
        setattr(answers, name, answer)
    channel = youtube.Channel(tmp_path, youtube.Google("the-id", "the-secret"))
    channel._store("the-token")
    with pytest.raises(youtube.UploadError, match=says):
        channel.upload(video, "T", "D", "public", lambda done: None)
    assert channel.connected() == ("insert" in refusal)
