import { expect, type Browser, type Page } from "@playwright/test";

/** The seed-demo accounts. Their passwords come from the environment, never from the repo. */
export const PASSWORD = process.env.E2E_PASSWORD ?? "";
export const ADMIN_PASSWORD = process.env.E2E_ADMIN_PASSWORD ?? "";
export const BUYER = "buyer@demo.usta.kg";
export const SELLER = "seller@demo.usta.kg";
export const ADMIN = "admin@demo.usta.kg";
export const HAVE_ACCOUNTS = Boolean(PASSWORD && ADMIN_PASSWORD);

// One signed-in page per account for the whole run: the API allows 10 sign-ins per 5 minutes
// per address, and a returning user is restored from the refresh cookie anyway.
const sessions = new Map<string, Page>();

export async function signIn(browser: Browser, email: string, password: string, next = "/ru"): Promise<Page> {
  const existing = sessions.get(email);
  if (existing && !existing.isClosed()) {
    await existing.goto(next);
    return existing;
  }
  const page = await (await browser.newContext()).newPage();
  sessions.set(email, page);
  await page.goto(`/ru/login?next=${encodeURIComponent(next)}`);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Пароль").fill(password);
  await page.getByRole("button", { name: "Войти" }).click();
  await expect(page).toHaveURL(new RegExp(`${next.replace(/[/?]/g, "\\$&")}$`));
  return page;
}

/** Order the logo gig and pay through the fake provider's checkout page. Returns the order path. */
export async function orderAndPay(page: Page, brief: string): Promise<string> {
  await page.goto("/ru/search?query=логотип");
  await page.getByRole("link", { name: /Сделаю логотип/ }).click();
  await page.getByLabel("Что нужно исполнителю").fill(brief);
  await page.getByRole("button", { name: /Заказать за/ }).click();

  await expect(page).toHaveURL(/\/ru\/checkout\/fake\?payment=/);
  await expect(page.getByText(/Тестовый режим/)).toBeVisible();
  await page.getByRole("button", { name: "Оплатить", exact: true }).click();

  await expect(page).toHaveURL(/\/ru\/orders\/\d+$/);
  await expect(page.getByText("В работе")).toBeVisible();
  await expect(page.getByText("Деньги на платформе")).toBeVisible();
  return new URL(page.url()).pathname;
}
