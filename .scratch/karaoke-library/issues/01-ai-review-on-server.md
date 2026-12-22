# 01: AI review works on the server

**What to build:** A song made on the server with the AI review ticked is reviewed using the owner's Claude subscription. See the "AI review on the server" decisions in `../spec.md`.

**Blocked by:** None (can start immediately).

**Status:** ready-for-human

- [x] The server image includes the Claude Code CLI, on x86_64 and aarch64
- [x] It logs in with `CLAUDE_CODE_OAUTH_TOKEN` from the server's env file; no `ANTHROPIC_API_KEY`, and no token in the repo
- [x] The review command runs with all built-in tools off and saves no sessions
- [x] Deployment notes explain `claude setup-token` and no longer say the review does not work there
- [ ] Checked by hand on the server: one song made with the review on shows that it ran (needs the owner to add the token)

## Comments

The code is merged. Still open:

- The image was built on x86_64 only, not on aarch64.
- Add the token on the server and deploy, as in the "AI review" section of `deploy/README.md`.
- Check by hand: make one song with the review on.
