#!/usr/bin/env bash
# Deploy karaoke-generator to the "main" server (ssh alias from ~/.ssh/config).
#
#   deploy/deploy.sh            # sync, build on the server, (re)start, install the Caddy site, smoke test
#   deploy/deploy.sh --no-build # sync and restart without rebuilding the image
set -euo pipefail

HOST=${DEPLOY_HOST:-main}
REMOTE_DIR=${DEPLOY_DIR:-karaoke-generator}
DOMAIN=karaoke.92.5.91.253.sslip.io
BUILD=1
[[ "${1:-}" == "--no-build" ]] && BUILD=0

cd "$(dirname "$0")/.."

echo "== syncing sources to $HOST:$REMOTE_DIR"
# only what the image build and compose need
rsync -azR --delete --exclude '__pycache__' \
  Dockerfile .dockerignore pyproject.toml README.md karaoke deploy "$HOST:$REMOTE_DIR/"

echo "== building and starting on $HOST"
ssh "$HOST" bash -s "$REMOTE_DIR" "$BUILD" <<'REMOTE'
set -euo pipefail
cd "$1"
if [[ ! -s ~/karaoke-generator.env ]]; then
  (umask 077; echo "KARAOKE_API_KEY=$(openssl rand -hex 24)" > ~/karaoke-generator.env)
  echo "API key created in ~/karaoke-generator.env"
fi
if [[ "$2" == "1" ]]; then
  docker compose -f deploy/compose.yaml build
fi
docker compose -f deploy/compose.yaml up -d
# Caddy site: copy only when it changed, then reload the running Caddy.
if ! cmp -s deploy/karaoke.caddy ~/caddy-sites/karaoke.caddy; then
  cp deploy/karaoke.caddy ~/caddy-sites/karaoke.caddy
  docker exec philou-web caddy reload --config /etc/caddy/Caddyfile
  echo "caddy site installed and reloaded"
fi
docker image prune -f >/dev/null
REMOTE

echo "== through Caddy: https://$DOMAIN/health"
curl -fsS --retry 30 --retry-delay 2 --retry-all-errors --max-time 20 "https://$DOMAIN/health" && echo

echo "== disk and memory on the host"
ssh "$HOST" 'df -h / | tail -1; free -m | head -2; docker stats --no-stream --format "{{.Name}}\t{{.MemUsage}}"'
