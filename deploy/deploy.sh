#!/usr/bin/env bash
# Build the production image here, copy it to the server, and switch over to it.
# The image goes straight over SSH, so no registry is involved and the server
# never spends its own CPU on a build. Usage: deploy/deploy.sh [ssh-host]
set -euo pipefail

HOST="${1:-thegatheringhall}"
DIR=/opt/image-search
cd "$(dirname "$0")/.."

echo "==> Building"
docker build --platform linux/amd64 -f deploy/Dockerfile -t image-search:latest .

echo "==> Copying to $HOST"
ssh "$HOST" "test -f $DIR/.env" || { echo "$DIR/.env is missing on $HOST; see deploy/.env.example" >&2; exit 1; }
ssh "$HOST" "docker image inspect image-search:latest >/dev/null 2>&1 && docker tag image-search:latest image-search:previous || true"
docker save image-search:latest | gzip | ssh "$HOST" "gunzip | docker load"
scp -q deploy/docker-compose.yml "$HOST:$DIR/docker-compose.yml"

echo "==> Migrating and restarting"
ssh "$HOST" "cd $DIR && docker compose run --rm -T web python manage.py migrate --noinput </dev/null && docker compose up -d --wait"

echo "==> Done"
ssh "$HOST" "cd $DIR && docker compose ps"
