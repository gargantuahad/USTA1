import { describe, expect, it } from "vitest";

import { contentSecurityPolicy, createNonce } from "./csp";

const directive = (policy: string, name: string) => policy.split("; ").find((part) => part.startsWith(`${name} `));

describe("contentSecurityPolicy", () => {
  it("allows only same-origin and nonce-carrying scripts in production", () => {
    const policy = contentSecurityPolicy("abc");
    expect(directive(policy, "script-src")).toBe("script-src 'self' 'nonce-abc' 'strict-dynamic'");
    expect(directive(policy, "style-src")).toBe("style-src 'self' 'nonce-abc'");
    expect(policy).not.toContain("unsafe");
    expect(policy).toContain("frame-ancestors 'none'");
    expect(policy).toContain("object-src 'none'");
  });
  it("relaxes only what the dev server needs", () => {
    const policy = contentSecurityPolicy("abc", { dev: true });
    expect(directive(policy, "script-src")).toContain("'unsafe-eval'");
    expect(directive(policy, "connect-src")).toBe("connect-src 'self' ws:");
  });
  it("upgrades insecure requests only on https sites", () => {
    expect(contentSecurityPolicy("abc")).not.toContain("upgrade-insecure-requests");
    expect(contentSecurityPolicy("abc", { https: true })).toContain("upgrade-insecure-requests");
  });
});

describe("createNonce", () => {
  it("is new every time and safe inside the header", () => {
    const nonces = new Set(Array.from({ length: 50 }, createNonce));
    expect(nonces.size).toBe(50);
    for (const nonce of nonces) expect(nonce).toMatch(/^[A-Za-z0-9+/]{22}==$/);
  });
});
