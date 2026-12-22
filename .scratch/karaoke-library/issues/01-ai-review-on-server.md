# 01: AI review works on the server

**What to build:** A song made on the server with the AI review ticked is reviewed using the owner's Claude subscription. See the "AI review on the server" decisions in `../spec.md`.

**Blocked by:** None (can start immediately).

**Status:** ready-for-human

- [x] The server image includes the Claude Code CLI, on x86_64 and aarch64
- [x] It logs in with `CLAUDE_CODE_OAUTH_TOKEN` from the server's env file; no `ANTHROPIC_API_KEY`, and no token in the repo
- [x] The review command runs with all built-in tools off and saves no sessions
- [ ] Deployment notes explain `claude setup-token` and no longer say the review does not work there
- [ ] Checked by hand on the server: one song made with the review on shows that it ran (needs the owner to add the token)

## Comments

The code is merged. Still open:

- The image was built on x86_64 only, not on aarch64.
- `deploy/README.md` still needs updating; it had another session's uncommitted changes. Replace the "`llm_review` does not work here" bullet, and the note that the stem cache is not removed on delete, with:
  - Run `claude setup-token` on a computer with a browser (the token lasts one year).
  - Add `CLAUDE_CODE_OAUTH_TOKEN=<token>` to `~/karaoke-generator.env` on the server. No `ANTHROPIC_API_KEY`, which would be used instead and billed per use. Never commit the token.
  - Run `deploy/deploy.sh` (after only renewing the token, `--no-build` is enough; `docker compose restart` does not re-read the env file).
- Check by hand: make one song with the review on.
