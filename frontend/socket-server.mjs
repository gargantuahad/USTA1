// Serves the production build on a unix socket, for hosts that give each website a socket
// instead of a port (PythonAnywhere: ops/pythonanywhere/web.sh, docs/PYTHONANYWHERE.md).
// Everywhere else use the standalone server, as the Dockerfile does.
//
//   npm run build && NODE_ENV=production node socket-server.mjs /path/to/socket
//
// API_URL, SITE_URL and ALLOW_INDEXING are read at start-up, as with `next start`.
import { rmSync } from "node:fs";
import { createServer } from "node:http";

import next from "next";

const socket = process.argv[2];
if (!socket) {
  console.error("usage: node socket-server.mjs <unix socket path>");
  process.exit(2);
}

const app = next({ dev: false, dir: import.meta.dirname });
const handle = app.getRequestHandler();
await app.prepare();

rmSync(socket, { force: true }); // left behind if the last run was killed
createServer((request, response) => {
  // A unix socket connection has no peer address. When a request comes without
  // X-Forwarded-For, Next fills it in from that address on the way to the API, and would send
  // "undefined". The peer is the host's proxy on this machine, so say so. With the header
  // present (the host's proxy always sets it), Next forwards it unchanged.
  request.headers["x-forwarded-for"] ??= "127.0.0.1";
  return handle(request, response);
}).listen(socket, () => {
  console.log(`> Usta web app on ${socket}`);
});
