import { expect, test } from "@playwright/test";

/** Every page carries a Content-Security-Policy with a fresh nonce, and Next.js puts that nonce
 * on its scripts (without it the page would not run at all). */
const scriptSrc = (policy: string) => policy.split("; ").find((part) => part.startsWith("script-src ")) ?? "";
const nonceOf = (policy: string) => /'nonce-([^']+)'/.exec(policy)?.[1];

test("pages send a nonce-based CSP", async ({ request }) => {
  const first = await request.get("/ru");
  const second = await request.get("/ru/search");
  const policies = [first, second].map((response) => response.headers()["content-security-policy"] ?? "");

  for (const policy of policies) {
    expect(scriptSrc(policy)).toMatch(/^script-src 'self' 'nonce-[^']+' 'strict-dynamic'$/);
    expect(policy).toContain("frame-ancestors 'none'");
  }
  expect(nonceOf(policies[0] ?? "")).not.toBe(nonceOf(policies[1] ?? ""));

  const html = await first.text();
  const nonce = nonceOf(policies[0] ?? "");
  const scripts = html.match(/<script\b[^>]*>/g) ?? [];
  expect(scripts.length).toBeGreaterThan(0);
  for (const tag of scripts) expect(tag).toContain(`nonce="${nonce}"`);
});

test("injected markup cannot run script", async ({ page }) => {
  // What an XSS bug looks like: user text rendered as HTML, carrying an inline event handler.
  // Without the policy, the broken image would run the handler.
  await page.goto("/ru");
  const result = await page.evaluate(async () => {
    const violations: string[] = [];
    document.addEventListener("securitypolicyviolation", (event) => violations.push(event.effectiveDirective));
    const box = document.createElement("div");
    box.innerHTML = '<img src="/missing.png" onerror="window.__xss = true">';
    document.body.append(box);
    await new Promise((resolve) => setTimeout(resolve, 300));
    return { ran: (window as unknown as { __xss?: boolean }).__xss ?? false, violations };
  });
  expect(result.ran).toBe(false);
  expect(result.violations).toContain("script-src-attr");
});
