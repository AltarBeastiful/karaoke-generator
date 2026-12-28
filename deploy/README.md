# Deployment on the second server

Target: the `second` host (Oracle Cloud A1, Ubuntu 26.04, aarch64, 2 cores, 11 GB RAM, no swap),
used only by this app.

- `deploy/compose.yaml` runs the app and its own Caddy (`deploy/caddy/Caddyfile`);
- the domain is `karaoke.130.110.243.27.sslip.io`, so there is no DNS work;
- ports 80 and 443 (TCP) must be open in the Oracle VCN security list. Docker handles the host firewall.

URL: <https://karaoke.130.110.243.27.sslip.io>

## Deploy

```
deploy/deploy.sh              # rsync, build on the server, start, reload Caddy, smoke test
deploy/deploy.sh --no-build   # restart only
```

The stock backgrounds (`karaoke/backgrounds/*.jpg`, 1920×1080) are licensed and this repository is
public, so git ignores them. The deploy copies them from your checkout: deploying from a checkout without
them removes them from the server, and the form then offers only the default and an upload.

## Access

Every job route needs the API key, generated on first deploy:

```
ssh second cat karaoke-generator.env
```

Paste it into the form's "API key" field. Links opened in the browser carry it as `?key=`.
Once given, the browser keeps it in a cookie for a year. Changing the key asks everyone again.

## Resources

- One song at a time, memory capped at 9 GB, songs up to 12 minutes (the app's default).
- The image carries the separation models, about 1.3 GB of them for Kim, Resurrection and the backing-vocal split. On these two cores
  Kim takes about 7 times the song's length and needs 3.3 GB; songs behind it wait in the queue.
- The app re-queues an interrupted job on restart, so a job that crashes it every time loops.
  Delete the job to stop it.
- Disk: everything in the data volume counts towards 40 GB (set `KARAOKE_STORAGE_GB` in
  `~/karaoke-generator.env` to change it); `/list` shows how much is used. Vocals and instrumental are
  cleared only when that runs out, `htdemucs` ones first, and remade when the preview is opened.
  Videos, uploaded songs and timing are never removed automatically: once they alone reach the limit,
  new uploads are refused until karaoke are deleted. A failed karaoke with no video is removed after
  7 days (`KARAOKE_FAILED_DAYS`). The image and Docker's build cache are not counted.

## Modal

Kim and Resurrection run on a GPU at Modal when the server has a token; without one, and whenever a
call fails, they run on the server's processor. `htdemucs` always runs on the server. The second
aligners, [Echora and HyperSync](../README.md#a-second-aligner-optional), run only at Modal: a call that
fails leaves the karaoke without one, and its making record says why. Set it up once:

1. Create an account at <https://modal.com> and add a payment method.
2. Set the spending limit at <https://modal.com/settings/usage>: "Workspace usage limit" (everything,
   free credit included) or "Workspace spend limit" (what you pay after the credit).
3. Create a token at <https://modal.com/settings/tokens> and add it to `~/karaoke-generator.env`
   on the server: `MODAL_TOKEN_ID=<id>` and `MODAL_TOKEN_SECRET=<secret>`.
4. Run `deploy/deploy.sh`. It publishes the function (`karaoke/modal_app.py`) from the new image;
   the first time, Modal builds its own image with the models, which takes a few minutes.

After `deploy/deploy.sh --no-build` the function is published again too. Never put the token in the
repository. Modal reaching the limit counts as a failed call: the karaoke is made on the server and
the list says why.

## AI review

The AI review uses the owner's Claude subscription through the Claude Code CLI in the image.
Set it up once:

1. On a computer with a browser, run `claude setup-token` and copy the token (it lasts one year).
2. On the server, add it to `~/karaoke-generator.env`, next to `KARAOKE_API_KEY`:
   `CLAUDE_CODE_OAUTH_TOKEN=<token>`
3. Run `deploy/deploy.sh`. After only renewing the token, `deploy/deploy.sh --no-build` is enough;
   `docker compose restart` does not re-read the env file.

Do not set `ANTHROPIC_API_KEY`: it would be used instead of the token and billed per use.
Never put the token in the repository. When the review cannot run, the video is still made and
the list says why.

## YouTube upload

The list's **Connect YouTube** needs a Google OAuth client. Set it up once, at
<https://console.cloud.google.com>, signed in to the account that owns the channel:

1. Create a project and enable **YouTube Data API v3**.
2. Under **Google Auth Platform**, create the consent screen: audience **External** ("Internal" needs a
   Google Workspace organisation), your address as support and developer contact, and accept the API
   Services User Data Policy.
3. Under **Data access**, add only `https://www.googleapis.com/auth/youtube.upload`. Google lists it as
   sensitive.
4. Under **Clients**, create a **Web application** client with the redirect URIs
   `https://karaoke.130.110.243.27.sslip.io/youtube/callback` and
   `http://localhost:8000/youtube/callback`. Google accepts the `sslip.io` address and adds `sslip.io` to
   the authorised domains. Copy the secret from the dialog that follows.
5. Add `KARAOKE_YOUTUBE_CLIENT_ID=<id>` and `KARAOKE_YOUTUBE_CLIENT_SECRET=<secret>` to
   `~/karaoke-generator.env` on the server, and run `deploy/deploy.sh`.
6. Under **Audience**, publish the app to **In production**: in "Testing" only listed test users can
   connect, and the connection expires after 7 days. First fill in the **Branding**
   page, or **Publish app** stays greyed out: home page
   `https://karaoke.130.110.243.27.sslip.io/about`, privacy policy
   `https://karaoke.130.110.243.27.sslip.io/privacy` (the app serves both once step 5 is done). Unverified,
   Google shows a warning page when you connect,
   and the Audience page says the app requires verification: for one owner there is no need to submit it.

Never put the client secret in the repository.

## Operations

```
ssh second
cd karaoke-generator
docker compose -f deploy/compose.yaml logs -f --tail 100
docker compose -f deploy/compose.yaml restart
docker run --rm -v karaoke-generator_data:/data alpine du -sh /data/jobs /data/stems
```
