import { describe, expect, it } from "vitest";

import { ApiError, errorMessage, unwrap } from "./errors";

describe("errorMessage", () => {
  it("reads a FastAPI detail string", () => {
    expect(errorMessage({ detail: "Order is completed" }, "x")).toBe("Order is completed");
  });
  it("joins validation errors with their fields", () => {
    const error = { detail: [{ loc: ["body", "title"], msg: "too short" }, { loc: ["body", "price"], msg: "required" }] };
    expect(errorMessage(error, "x")).toBe("title: too short; price: required");
  });
  it("falls back", () => {
    expect(errorMessage(null, "fallback")).toBe("fallback");
    expect(errorMessage({ detail: [] }, "fallback")).toBe("fallback");
  });
});

describe("unwrap", () => {
  it("returns data on success", () => {
    expect(unwrap({ data: 5, response: new Response(null, { status: 200 }) })).toBe(5);
  });
  it("throws an ApiError with the status", () => {
    const failed = () => unwrap({ error: { detail: "nope" }, response: new Response(null, { status: 409 }) });
    expect(failed).toThrow(ApiError);
    expect(failed).toThrow("nope");
  });
});
