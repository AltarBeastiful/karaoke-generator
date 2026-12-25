# 02: Connect and disconnect the channel

**What to build:** the list has **Connect YouTube**. It takes the owner to Google's consent page and back to the list, which then shows the channel as connected, also after a restart. **Disconnect** removes the connection. See the spec's decisions on the YouTube module, the API, the callback and the stored connection.

**Blocked by:** None to build it with the stand-in; checking it against Google needs 01.

**Status:** resolved

- [x] One YouTube module holds everything that talks to Google, and the app takes it as an argument, so tests pass a stand-in
- [x] Without the client ID and secret, the list looks as it does today and the routes refuse
- [x] Connecting and disconnecting need the API key; the callback accepts only a single-use, short-lived `state`, and a bad, reused or expired one connects nothing
- [x] Refusing or closing Google's page leaves a plain message and nothing connected
- [x] The refresh token is in the data folder, readable by the app's user only, and never returned or logged
- [x] API tests with the stand-in and a browser test of the list's controls
- [x] README lists the two variables and the new routes

## Comments

- Closing Google's consent page sends nothing back to the app, so it cannot show a message for that: the list just goes on offering **Connect YouTube**, with nothing connected. Only an explicit refusal (Cancel on Google's page) shows one.
- Built and tested with stand-ins only; checking it against Google needs 01.
