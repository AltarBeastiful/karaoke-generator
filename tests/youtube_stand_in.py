"""In place of the module that talks to Google: see karaoke/youtube.py."""
import threading
from pathlib import Path
from urllib.parse import urlencode

TOKEN = "refresh-token-that-must-not-leak"


class Google:
    def __init__(self, consent_page="https://accounts.google.test/consent"):
        self.consent_page = consent_page
        self.token = TOKEN  # what the next exchange gives
        self.exchanged = []  # the codes Google was asked to exchange
        self.refuse = None  # set to an exception to have the exchange fail
        self.asked = None  # what the last consent address was made for
        self.attempts = []  # what each upload was given, however it went
        self.uploads = []  # and those YouTube accepted
        self.fail = None  # set to an exception to have uploads fail
        self.gate = threading.Event()  # clear it to hold an upload half-way
        self.gate.set()

    def consent(self, redirect_uri, state):
        self.asked = {"redirect_uri": redirect_uri, "state": state, "verifier": "verifier-" + state}
        return self.consent_page + "?" + urlencode({"state": state}), self.asked["verifier"]

    def exchange(self, redirect_uri, code, verifier):
        assert (redirect_uri, verifier) == (self.asked["redirect_uri"], self.asked["verifier"])
        self.exchanged.append(code)
        if self.refuse:
            raise self.refuse
        return self.token

    def upload(self, refresh_token, path, title, description, visibility, progress):
        assert refresh_token == self.token
        asked = {"video": Path(path).read_bytes(), "title": title, "description": description,
                 "visibility": visibility}
        self.attempts.append(asked)
        progress(0.5)
        while not self.gate.wait(0.01):
            progress(0.5)
        if self.fail:
            raise self.fail
        self.uploads.append(asked)
        return f"https://youtu.be/video{len(self.uploads)}"
