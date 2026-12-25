# 02: Connect and disconnect the channel

**What to build:** the list has **Connect YouTube**. It takes the owner to Google's consent page and back to the list, which then shows the channel as connected, also after a restart. **Disconnect** removes the connection. See the spec's decisions on the YouTube module, the API, the callback and the stored connection.

**Blocked by:** None to build it with the stand-in; checking it against Google needs 01.

**Status:** ready-for-agent

- [ ] One YouTube module holds everything that talks to Google, and the app takes it as an argument, so tests pass a stand-in
- [ ] Without the client ID and secret, the list looks as it does today and the routes refuse
- [ ] Connecting and disconnecting need the API key; the callback accepts only a single-use, short-lived `state`, and a bad, reused or expired one connects nothing
- [ ] Refusing or closing Google's page leaves a plain message and nothing connected
- [ ] The refresh token is in the data folder, readable by the app's user only, and never returned or logged
- [ ] API tests with the stand-in and a browser test of the list's controls
- [ ] README lists the two variables and the new routes
