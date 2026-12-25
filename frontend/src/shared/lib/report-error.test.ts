// @vitest-environment jsdom
import { expect, it, vi } from "vitest";

import { ApiError } from "../api/errors";
import { reportError, watchErrors } from "./report-error";

it("reports an error once, without the query string, and skips failed requests", () => {
  const fetchMock = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })));
  vi.stubGlobal("fetch", fetchMock);
  window.history.pushState({}, "", "/ru/reset-password?token=secret");

  reportError(new Error("boom"));
  reportError(new Error("boom"));
  reportError(new ApiError("Order not found", 404));
  reportError(new TypeError("Failed to fetch"));
  expect(fetchMock).toHaveBeenCalledTimes(1);
  const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
  expect(url).toBe("/api/v1/client-errors");
  expect(JSON.parse(String(init.body))).toEqual({ message: "Error: boom", path: "/ru/reset-password" });

  const stop = watchErrors();
  window.dispatchEvent(new ErrorEvent("error", { filename: "chrome-extension://x/a.js", message: "theirs" }));
  window.dispatchEvent(new ErrorEvent("error", { filename: `${window.location.origin}/a.js`, message: "ours" }));
  stop();
  expect(fetchMock).toHaveBeenCalledTimes(2);
});
