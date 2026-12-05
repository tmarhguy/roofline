#!/usr/bin/env bash
# Pull-based deploy with health-gated rollback. Run from cron on the EC2 host:
#   */5 * * * * cd ~/roofline && ./scripts/deploy.sh >> deploy.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
exec 9>/tmp/roofline-deploy.lock; flock -n 9 || exit 0
set -a; . ./.env; set +a
REF="${DEPLOY_REF:-origin/main}"
git fetch --quiet origin
CURRENT=$(git rev-parse HEAD)
TARGET=$(git rev-parse "$REF")
[ "$CURRENT" = "$TARGET" ] && exit 0
if [ -f .deploy-failed ] && [ "$(cat .deploy-failed)" = "$TARGET" ]; then exit 0; fi
log() { echo "$(date -Is) $*"; }
log "deploying $TARGET (current $CURRENT)"
git checkout --quiet --detach "$TARGET"
if docker compose up -d --build --wait --wait-timeout 120 && ./scripts/smoke.sh "http://localhost:${APP_PORT}"; then
  log "deploy OK"; rm -f .deploy-failed
else
  log "deploy FAILED: rolling back to $CURRENT"
  echo "$TARGET" > .deploy-failed
  git checkout --quiet --detach "$CURRENT"
  docker compose up -d --build --wait --wait-timeout 120
  ./scripts/smoke.sh "http://localhost:${APP_PORT}" && log "rollback OK"
  exit 1
fi
