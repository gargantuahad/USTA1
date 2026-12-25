import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

import {
  ADMIN,
  ADMIN_PASSWORD,
  BUYER,
  cspViolations,
  HAVE_ACCOUNTS,
  orderAndPay,
  PASSWORD,
  recordCspViolations,
  SELLER,
  signIn,
} from "./support";

/** Every screen is checked with axe against WCAG 2.2 A and AA (plus axe's best practices), and
 * for anything the Content-Security-Policy blocked. A problem fails the test with the details. */
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"];

async function audit(page: Page, label: string): Promise<void> {
  await page.waitForLoadState("networkidle");
  await expect(page.locator("main")).toBeVisible();
  const { violations } = await new AxeBuilder({ page }).withTags(TAGS).analyze();
  const report = violations.map((v) => ({
    rule: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.slice(0, 5).map((n) => `${n.target.join(" ")}: ${n.failureSummary?.split("\n")[1]?.trim() ?? ""}`),
  }));
  // Soft, so one run lists the problems on every page, not just the first.
  expect.soft(report, `${label} (${page.url()})`).toEqual([]);
  expect.soft(await cspViolations(page), `CSP on ${label}`).toEqual([]);
}

async function auditAll(page: Page, paths: string[]): Promise<void> {
  for (const path of paths) {
    await page.goto(path);
    await audit(page, path);
  }
}

test.beforeEach(async ({ context }) => {
  await recordCspViolations(context);
});

test("public pages", async ({ page }) => {
  await auditAll(page, [
    "/ru",
    "/ky",
    "/en",
    "/ru/search",
    `/ru/search?query=${encodeURIComponent("логотип")}&sort=price_asc`,
    "/ru/search?query=zzzz-nothing",
    "/ru/gigs/1",
    "/ru/login",
    "/ru/register",
    "/ru/forgot-password",
    "/ru/help",
    "/ky/legal/terms",
    "/ru/legal/privacy",
    "/ru/no-such-page",
  ]);
});

test("public pages on a phone", async ({ browser }) => {
  const context = await browser.newContext({ viewport: { width: 375, height: 812 }, isMobile: true });
  await recordCspViolations(context);
  const page = await context.newPage();
  await auditAll(page, ["/ru", "/ru/search", "/ru/gigs/1", "/ru/login"]);
});

test.describe("signed-in pages", () => {
  test.skip(!HAVE_ACCOUNTS, "Set E2E_PASSWORD and E2E_ADMIN_PASSWORD");
  test.describe.configure({ mode: "serial" });

  test("buyer", async ({ browser }) => {
    const page = await signIn(browser, BUYER, PASSWORD);
    const order = await orderAndPay(page, "Проверка доступности");
    await audit(page, "order page");
    await page.getByRole("button", { name: "Открыть спор" }).click();
    await expect(page.getByLabel("Опишите проблему")).toBeFocused();
    await audit(page, "dispute form");
    await page.getByRole("button", { name: "Отмена" }).click();
    await expect(page.getByLabel("Опишите проблему")).toHaveCount(0);

    await auditAll(page, ["/ru/orders", "/ru/favorites", "/ru/notifications", "/ru/account", `/ru/gigs/1`]);
    expect(order).toMatch(/^\/ru\/orders\/\d+$/);
  });

  test("seller", async ({ browser }) => {
    const page = await signIn(browser, SELLER, PASSWORD);
    await auditAll(page, ["/ru/seller/gigs", "/ru/seller/gigs/new", "/ru/seller/earnings", "/ru/orders"]);
  });

  test("admin", async ({ browser }) => {
    const page = await signIn(browser, ADMIN, ADMIN_PASSWORD, "/ru/admin");
    await auditAll(page, [
      "/ru/admin",
      ...["moderation", "reports", "disputes", "users", "finance", "categories", "audit", "errors"].map((name) => `/ru/admin/${name}`),
    ]);
  });
});
