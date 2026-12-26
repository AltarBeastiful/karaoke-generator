#!/usr/bin/env bash
# Deploy karaoke-generator to the "second" server (ssh alias from ~/.ssh/config).
#
#   deploy/deploy.sh            # sync, build on the server, (re)start, reload Caddy, smoke test
#   deploy/deploy.sh --no-build # sync and restart without rebuilding the image
set -euo pipefail

HOST=${DEPLOY_HOST:-second}
REMOTE_DIR=${DEPLOY_DIR:-karaoke-generator}
DOMAIN=karaoke.130.110.243.27.sslip.io
BUILD=1
[[ "${1:-}" == "--no-build" ]] && BUILD=0

cd "$(dirname "$0")/.."
# the server gets no .git, so the image is told which commit it is built from
VERSION=$(git rev-parse --short HEAD)

echo "== syncing sources to $HOST:$REMOTE_DIR"
# only what the image build and compose need
rsync -azR --delete --exclude '__pycache__' \
  Dockerfile .dockerignore pyproject.toml README.md karaoke deploy "$HOST:$REMOTE_DIR/"

echo "== building and starting on $HOST"
ssh "$HOST" bash -s "$REMOTE_DIR" "$BUILD" "$VERSION" <<'REMOTE'
set -euo pipefail
cd "$1"
if [[ ! -s ~/karaoke-generator.env ]]; then
  (umask 077; echo "KARAOKE_API_KEY=$(openssl rand -hex 24)" > ~/karaoke-generator.env)
  echo "API key created in ~/karaoke-generator.env"
fi
if [[ "$2" == "1" ]]; then
  KARAOKE_VERSION="$3" docker compose -f deploy/compose.yaml build
fi
docker compose -f deploy/compose.yaml up -d
docker compose -f deploy/compose.yaml exec -T caddy caddy reload --config /etc/caddy/Caddyfile </dev/null
# publish the Modal function, from the image and with the token the app has, so it is the same code
# (`exec` reads standard input, which here is the rest of this script: give it none)
if grep -q '^MODAL_TOKEN_ID=.' ~/karaoke-generator.env; then
  echo "== publishing the Modal function"
  docker compose -f deploy/compose.yaml exec -T app modal deploy -m karaoke.modal_app </dev/null ||
    echo "WARNING: not published; until it is, Kim and Resurrection fall back to this server" >&2
fi
docker image prune -f >/dev/null
REMOTE

echo "== through Caddy: https://$DOMAIN/health"
curl -fsS --retry 30 --retry-delay 2 --retry-all-errors --max-time 20 "https://$DOMAIN/health" && echo

echo "== disk and memory on the host"
ssh "$HOST" 'df -h / | tail -1; free -m | head -2; docker stats --no-stream --format "{{.Name}}\t{{.MemUsage}}"'
