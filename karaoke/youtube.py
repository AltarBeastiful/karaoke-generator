"""Everything that talks to Google, and the connection to the owner's YouTube channel.

`Google` makes the calls, and the app takes it as an argument, so that tests pass a stand-in. `Channel`
keeps what connecting needs on this side: the consent under way and, in the data folder, the refresh token.
Only permission to upload is asked for.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_FILE = "youtube.json"  # in the data folder
CONSENT_SECONDS = 600  # how long Google's page has to send the browser back
TOKEN_URI = "https://oauth2.googleapis.com/token"
MUSIC = "10"  # YouTube's category
CHUNK = 2 * 1024 * 1024  # of an upload; progress is told and a cancel is seen between two
NOT_SET_UP = "uploading to YouTube is not set up on this server"
NOT_CONNECTED = "YouTube is not connected: connect it, then upload again"


class UploadError(Exception):
    """Why a video is not on YouTube, in words for the owner."""


class Google:
    """The calls to Google, for one OAuth client. Its libraries are imported only when used."""

    def __init__(self, client_id: str, client_secret: str):
        self.client_id, self.client_secret = client_id, client_secret

    def _flow(self, redirect_uri: str, **options):
        from google_auth_oauthlib.flow import Flow

        client = {"client_id": self.client_id, "client_secret": self.client_secret,
                  "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                  "token_uri": TOKEN_URI}
        return Flow.from_client_config({"web": client}, scopes=SCOPES, redirect_uri=redirect_uri, **options)

    def consent(self, redirect_uri: str, state: str) -> tuple[str, str]:
        """The address of Google's consent page, and what `exchange` must be given with its answer."""
        flow = self._flow(redirect_uri, state=state)
        # offline, with the consent asked every time: only then is there a refresh token, also on reconnecting
        url, _ = flow.authorization_url(access_type="offline", prompt="consent")
        return url, flow.code_verifier

    def exchange(self, redirect_uri: str, code: str, verifier: str) -> str:
        """The refresh token for the code Google sent the browser back with."""
        flow = self._flow(redirect_uri, code_verifier=verifier)
        flow.fetch_token(code=code)
        if not flow.credentials.refresh_token:
            raise RuntimeError("Google gave no refresh token")
        return flow.credentials.refresh_token

    def upload(self, refresh_token: str, path: Path, title: str, description: str, visibility: str,
               progress: Callable[[float], None]) -> str:
        """Put the video at `path` on the channel and return its address. `progress` is told how much of it
        has been sent, and may raise to give up; it is not called once YouTube has the whole video."""
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload

        owner = Credentials(None, refresh_token=refresh_token, token_uri=TOKEN_URI, client_id=self.client_id,
                            client_secret=self.client_secret, scopes=SCOPES)
        videos = build("youtube", "v3", credentials=owner, cache_discovery=False).videos()
        media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
        try:
            body = {"snippet": {"title": title, "description": description, "categoryId": MUSIC},
                    "status": {"privacyStatus": visibility, "selfDeclaredMadeForKids": False}}
            request = videos.insert(part="snippet,status", body=body, media_body=media)
            answer = None
            while answer is None:
                sent, answer = request.next_chunk(num_retries=3)
                if answer is None and sent:
                    progress(sent.progress())
            return "https://youtu.be/" + answer["id"]
        finally:
            media.stream().close()


def from_env() -> Google | None:
    """Google's side, if the server has an OAuth client."""
    client_id = os.environ.get("KARAOKE_YOUTUBE_CLIENT_ID")
    client_secret = os.environ.get("KARAOKE_YOUTUBE_CLIENT_SECRET")
    return Google(client_id, client_secret) if client_id and client_secret else None


class Channel:
    """The owner's channel: connected while its refresh token is stored."""

    def __init__(self, data: Path, google):
        self.google = google
        self.path = data / TOKEN_FILE
        self._pending = {}  # state -> (redirect_uri, verifier, deadline)
        self._lock = threading.Lock()

    def token(self) -> str | None:
        """The refresh token. Never to be logged or sent to a client."""
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))["refresh_token"]
        except FileNotFoundError:
            return None

    def connected(self) -> bool:
        return self.token() is not None

    def start(self, redirect_uri: str) -> str:
        """Ask to connect: the address the browser should go to."""
        state = secrets.token_urlsafe(32)
        url, verifier = self.google.consent(redirect_uri, state)
        with self._lock:
            now = time.monotonic()
            self._pending = {s: p for s, p in self._pending.items() if p[2] > now}
            self._pending[state] = (redirect_uri, verifier, now + CONSENT_SECONDS)
        return url

    def finish(self, state: str, code: str, error: str) -> str:
        """Google sent the browser back. Says how it went: connected, refused, failed or expired."""
        with self._lock:
            pending = self._pending.pop(state, None)  # a state works once
        if not pending or pending[2] <= time.monotonic():
            return "expired"
        if error == "access_denied":
            return "refused"
        if error or not code:
            return "failed"
        try:
            self._store(self.google.exchange(pending[0], code, pending[1]))
        except Exception as e:  # only the kind: what Google or its libraries say may hold a secret
            logging.getLogger(__name__).warning("could not connect YouTube: %s", type(e).__name__)
            return "failed"
        return "connected"

    def _store(self, token: str) -> None:
        # a temporary file is made readable by its owner only, and takes the old one's place whole
        with tempfile.NamedTemporaryFile("w", dir=self.path.parent, prefix=TOKEN_FILE, delete=False,
                                         encoding="utf-8") as f:
            json.dump({"refresh_token": token}, f)
        os.replace(f.name, self.path)

    def disconnect(self) -> None:
        self.path.unlink(missing_ok=True)

    def upload(self, path: Path, title: str, description: str, visibility: str,
               progress: Callable[[float], None]) -> str:
        """`Google.upload` to the connected channel; why it failed is an `UploadError`. Disconnecting, or
        connecting again, stops it at its next report of progress."""
        token = self.token()
        if not token:
            raise UploadError(NOT_CONNECTED)

        def while_connected(done: float) -> None:
            if self.token() != token:
                raise UploadError("YouTube was disconnected during the upload")
            progress(done)

        try:
            return self.google.upload(token, path, title, description, visibility, while_connected)
        except UploadError:
            raise
        except Exception as e:  # only the kind: what Google or its libraries say may hold a secret
            logging.getLogger(__name__).warning("could not upload to YouTube: %s", type(e).__name__)
            from google.auth.exceptions import RefreshError

            if isinstance(e, RefreshError) and not e.retryable:
                if self.token() == token:  # not one connected since
                    self.disconnect()
                raise UploadError("Google no longer accepts the connection: connect YouTube again") from None
            raise UploadError(_why(e)) from None


def _why(error: Exception) -> str:
    """A failed upload in plain words. Of what Google says, only its short codes are repeated."""
    status = getattr(getattr(error, "resp", None), "status", None)  # of an HttpError
    if status is None:
        from google.auth.exceptions import RefreshError, TransportError
        from httplib2 import HttpLib2Error

        if isinstance(error, (OSError, HttpLib2Error, TransportError, RefreshError)):
            return "could not reach YouTube: try again"
        return f"could not upload to YouTube ({type(error).__name__})"
    try:
        reason = json.loads(error.content)["error"]["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        reason = ""
    reason = reason if isinstance(reason, str) and reason.isalnum() else ""
    if reason in ("quotaExceeded", "dailyLimitExceeded", "uploadLimitExceeded"):
        return "YouTube’s daily limit is reached: try again tomorrow"
    if reason == "rateLimitExceeded":
        return "YouTube is being asked too often: try again in a while"
    if reason == "youtubeSignupRequired":
        return "this Google account has no YouTube channel: create one, then upload again"
    if status == 401 or reason == "insufficientPermissions":
        return "YouTube did not allow the upload: disconnect, then connect YouTube again"
    return f"YouTube refused the upload ({' '.join(filter(None, (str(status), reason)))})"
