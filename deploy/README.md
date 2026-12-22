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

## Access

Every job route needs the API key, generated on first deploy:

```
ssh second cat karaoke-generator.env
```

Paste it into the form's "API key" field. Links opened in the browser carry it as `?key=`.

## Resources

- One song at a time, memory capped at 9 GB, songs up to 12 minutes (the app's default).
- The app re-queues an interrupted job on restart, so a job that crashes it every time loops.
  Delete the job to stop it.
- Disk: each job keeps its upload, stems and video, and nothing expires. Delete old jobs with
  `DELETE /jobs/{id}`; the stem cache (`/data/stems` in the volume) is not removed with them.
- `llm_review` does not work here: the image has no Claude CLI. Jobs that ask for it keep the
  automatic result.

## Operations

```
ssh second
cd karaoke-generator
docker compose -f deploy/compose.yaml logs -f --tail 100
docker compose -f deploy/compose.yaml restart
docker run --rm -v karaoke-generator_data:/data alpine du -sh /data/jobs /data/stems
```
