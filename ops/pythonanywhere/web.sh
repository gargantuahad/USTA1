#!/usr/bin/env bash
# The web app on a unix socket, started by site.sh (docs/PYTHONANYWHERE.md).
#
# Serves the build from `npm run build` with a Node 22 that nvm installed, or else the
# system's Node. Next reads SITE_URL and ALLOW_INDEXING from frontend/.env.production.local;
# variables that are already set, such as API_URL from site.sh, win.
set -euo pipefail
socket=${1:?usage: web.sh <unix socket path>}
cd "$(dirname "$0")/../../frontend"
home=~ # from the user database when HOME is not set
for node_bin in "${NVM_DIR:-$home/.nvm}"/versions/node/v22.*/bin; do
  if [[ -x $node_bin/node ]]; then PATH=$node_bin:$PATH; fi
done
export NODE_ENV=production
exec node socket-server.mjs "$socket"
