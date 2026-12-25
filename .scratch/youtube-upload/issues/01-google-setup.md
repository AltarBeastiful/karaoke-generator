# 01: Set up the Google project

**What to build:** the owner does Google's side once, so that the server can ask to upload to their channel: a Google Cloud project with the YouTube Data API on, a web OAuth client with the server's callback address, the consent screen "In production", and the client ID and secret in the server's env file. The steps are written into the deploy notes as they are done. The spec leaves open whether Google accepts the server's `sslip.io` address as a callback: answer it here, and if it doesn't, say so under Comments and raise the choice of another address before the other tickets are built.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] YouTube Data API enabled and a web OAuth client created, with the server's callback address and a `localhost` one for development
- [x] Consent screen set to "In production", asking for `youtube.upload` only
- [x] Client ID and secret are in the server's env file, not in the repository
- [x] The deploy notes give the steps, including what Google warned about or asked for

## Comments

2026-12-25: project `karaoke-generator` (`gold-contact-518812-i0`) created, YouTube Data API enabled,
consent screen External with `youtube.upload` only, web client `karaoke-generator web` with both
callback addresses. Google accepted the `sslip.io` address. Open: the env file and deploy, and
publishing, which is greyed out until the Branding page is complete (probably needs a public home page
and privacy policy, which the app does not have).

Later the same day: env variables set, deployed, `/about` and `/privacy` entered on the Branding page, and
the app published: **In production**. Google then says it "requires verification"; it was not submitted.
