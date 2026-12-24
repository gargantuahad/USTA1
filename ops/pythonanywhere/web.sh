#!/usr/bin/env bash
# PythonAnywhere website command for the web app (docs/PYTHONANYWHERE.md):
#
#   pa website create --domain example.kg \
#     --command '/home/USERNAME/USTA1/ops/pythonanywhere/web.sh ${DOMAIN_SOCKET}'
#
# Serves the build from `npm run build` on the unix socket PythonAnywhere gives the site, with
# Node from nvm. API_URL, SITE_URL and ALLOW_INDEXING come from frontend/.env.production.local.
set -euo pipefail
socket=${1:?usage: web.sh <unix socket path>}
cd "$(dirname "$0")/../../frontend"
export NVM_DIR=${NVM_DIR:-$HOME/.nvm}
set +u # nvm.sh reads unset variables
# shellcheck source=/dev/null
. "$NVM_DIR/nvm.sh"
set -u
if [[ -f .env.production.local ]]; then
  set -a
  # shellcheck source=/dev/null
  . ./.env.production.local
  set +a
fi
export NODE_ENV=production
exec node socket-server.mjs "$socket"
