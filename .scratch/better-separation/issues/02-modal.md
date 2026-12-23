# 02: Run Kim and Duality on Modal

**What to build:** When Modal is set up, Kim and Duality run there on a GPU with the same separation code; htdemucs stays on the server. When a call fails for any reason, the server's processor does the work and the karaoke says why.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] A deploy step in the repo publishes the function, with the models kept on Modal's side
- [ ] Without a Modal token in the server's environment, everything works as in ticket 01
- [ ] A failed call (stand-in in tests) falls back to the processor, and the list and details say why
- [ ] Cancelling the karaoke cancels the remote call
- [ ] A karaoke's details show where its tracks were made
- [ ] The deployment README has the setup steps, including the spending limit
- [ ] One real run on the owner's account records time and cost per song for both models

Needs the owner: create the Modal account, add a payment method, set the spending limit and give the server the token. Check Modal's current docs before writing the calls.

Spec: [better separation](../spec.md)
