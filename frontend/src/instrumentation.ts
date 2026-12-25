import type { Instrumentation } from "next";

import { API_PREFIX, serverApiUrl } from "@/shared/config/env";

/** One JSON line per server-side error, shaped like the API's log lines, so the log platform
 * can index and alert on both. Next prints the stack trace as well. The query string is left out:
 * links in emails carry tokens there. The API also keeps it for Admin > Errors, next to the
 * errors browsers report (src/shared/lib/report-error.ts). */
export const onRequestError: Instrumentation.onRequestError = async (error, request, context) => {
  const requestId = request.headers["x-request-id"];
  const message = error instanceof Error ? error.message : String(error);
  const path = request.path.split("?")[0] || "/";
  console.error(
    JSON.stringify({
      time: new Date().toISOString(),
      level: "error",
      logger: "web",
      message,
      digest: typeof error === "object" && error !== null && "digest" in error ? String(error.digest) : undefined,
      method: request.method,
      path,
      route: context.routePath,
      route_type: context.routeType,
      request_id: Array.isArray(requestId) ? requestId[0] : requestId,
    }),
  );
  await fetch(new URL(`${API_PREFIX}/client-errors`, serverApiUrl()), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message: `Server render: ${message}`.slice(0, 1000), path: path.slice(0, 500) }),
    signal: AbortSignal.timeout(3_000),
  }).catch(() => undefined);
};
