import type { Instrumentation } from "next";

/** One JSON line per server-side error, shaped like the API's log lines, so the log platform
 * can index and alert on both. Next prints the stack trace as well. The query string is left out:
 * links in emails carry tokens there. Browser-side errors are not collected yet (Sentry for the
 * site needs an account and a CSP entry; see ROADMAP.md). */
export const onRequestError: Instrumentation.onRequestError = async (error, request, context) => {
  const requestId = request.headers["x-request-id"];
  console.error(
    JSON.stringify({
      time: new Date().toISOString(),
      level: "error",
      logger: "web",
      message: error instanceof Error ? error.message : String(error),
      digest: typeof error === "object" && error !== null && "digest" in error ? String(error.digest) : undefined,
      method: request.method,
      path: request.path.split("?")[0],
      route: context.routePath,
      route_type: context.routeType,
      request_id: Array.isArray(requestId) ? requestId[0] : requestId,
    }),
  );
};
