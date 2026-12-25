"""In place of the module that talks to Google: see karaoke/youtube.py."""
from urllib.parse import urlencode

TOKEN = "refresh-token-that-must-not-leak"


class Google:
    def __init__(self, consent_page="https://accounts.google.test/consent"):
        self.consent_page = consent_page
        self.exchanged = []  # the codes Google was asked to exchange
        self.refuse = None  # set to an exception to have the exchange fail
        self.asked = None  # what the last consent address was made for

    def consent(self, redirect_uri, state):
        self.asked = {"redirect_uri": redirect_uri, "state": state, "verifier": "verifier-" + state}
        return self.consent_page + "?" + urlencode({"state": state}), self.asked["verifier"]

    def exchange(self, redirect_uri, code, verifier):
        assert (redirect_uri, verifier) == (self.asked["redirect_uri"], self.asked["verifier"])
        self.exchanged.append(code)
        if self.refuse:
            raise self.refuse
        return TOKEN
