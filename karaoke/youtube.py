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

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_FILE = "youtube.json"  # in the data folder
CONSENT_SECONDS = 600  # how long Google's page has to send the browser back


class Google:
    """The calls to Google, for one OAuth client. Its libraries are imported only when used."""

    def __init__(self, client_id: str, client_secret: str):
        self.client_id, self.client_secret = client_id, client_secret

    def _flow(self, redirect_uri: str, **options):
        from google_auth_oauthlib.flow import Flow

        client = {"client_id": self.client_id, "client_secret": self.client_secret,
                  "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                  "token_uri": "https://oauth2.googleapis.com/token"}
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
