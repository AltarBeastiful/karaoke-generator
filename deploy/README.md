# Deployment on the main server

Target: the `main` host (Ubuntu 24.04, aarch64, 2 cores, 10 GB RAM), shared with other services.
Same pattern as they use:

- the container joins the external Docker network `deploy_default` and publishes no port;
- philou's Caddy serves it from `/home/ubuntu/caddy-sites/karaoke.caddy`;
- the domain is `karaoke.92.5.91.253.sslip.io`, so there is no DNS work.

URL: <https://karaoke.92.5.91.253.sslip.io>

## Deploy

```
deploy/deploy.sh              # rsync, build on the server, start, install Caddy site, smoke test
deploy/deploy.sh --no-build   # restart only
```

## Access

Every job route needs the API key, generated on first deploy:

```
ssh main cat karaoke-generator.env
```

Paste it into the form's "API key" field. Links opened in the browser carry it as `?key=`.

## Resources

- One song at a time, memory capped at 4 GB, `cpu_shares: 512` so other services win contention.
- Songs are limited to 8 minutes. At 12 minutes the container was OOM-killed, and the app re-queues
  an interrupted job on restart, so a song that never fits would loop. Delete its job to stop it.
- Disk: each job keeps its upload, stems and video, and nothing expires. Delete old jobs with
  `DELETE /jobs/{id}`; the stem cache (`/data/stems` in the volume) is not removed with them.
- `llm_review` does not work here: the image has no Claude CLI. Jobs that ask for it keep the
  automatic result.

## Operations

```
ssh main
cd karaoke-generator
docker compose -f deploy/compose.yaml logs -f --tail 100
docker compose -f deploy/compose.yaml restart
docker run --rm -v karaoke-generator_data:/data alpine du -sh /data/jobs /data/stems
```
