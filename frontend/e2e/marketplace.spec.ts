import { expect, test } from "@playwright/test";

import { ADMIN, ADMIN_PASSWORD, BUYER, HAVE_ACCOUNTS, orderAndPay, PASSWORD, pngImage, SELLER, signIn } from "./support";

/** The marketplace happy path through the real UI, API and fake payment provider:
 * buy -> pay -> deliver -> accept -> review, then a new gig through moderation and a dispute.
 * Needs the seed-demo accounts (see support.ts). */
test.skip(!HAVE_ACCOUNTS, "Set E2E_PASSWORD and E2E_ADMIN_PASSWORD");
test.describe.configure({ mode: "serial" });

let orderUrl = "";
const gigTitle = `Нарисую иллюстрацию ${Date.now()}`;

test("a visitor can search and register", async ({ page }) => {
  await page.goto("/");
  await expect(page).toHaveURL(/\/ru$/);
  await page.getByLabel("Поиск").fill("логотип");
  await page.getByRole("button", { name: "Найти" }).click();
  await expect(page.getByRole("link", { name: /Сделаю логотип/ })).toBeVisible();

  await page.goto("/ru/register");
  await page.getByText("Продавать услуги").click();
  await page.getByLabel("Имя и фамилия").fill("Тест Тестов");
  await page.getByLabel("Email").fill(`e2e-${Date.now()}@example.com`);
  await page.getByLabel("Пароль").fill("long-enough-password");
  await page.getByRole("button", { name: "Создать аккаунт" }).click();
  await expect(page.getByText(/Мы отправили письмо/)).toBeVisible();
});

test("the buyer orders and pays", async ({ browser }) => {
  const page = await signIn(browser, BUYER, PASSWORD);
  orderUrl = await orderAndPay(page, "Логотип для кофейни «Алма»");
});

test("the seller delivers", async ({ browser }) => {
  const page = await signIn(browser, SELLER, PASSWORD, orderUrl);
  await page.getByRole("button", { name: "Сдать работу" }).click();
  await page.getByLabel("Комментарий к сдаче").fill("Готово: три варианта");
  await page.getByRole("button", { name: "Подтвердить" }).click();
  await expect(page.getByText("Сдан", { exact: true })).toBeVisible();

  const chat = page.getByRole("form", { name: "Переписка" });
  await chat.getByLabel("Сообщение…").fill("Посмотрите, пожалуйста");
  await chat.getByRole("button", { name: "Отправить" }).click();
  await expect(page.getByText("Посмотрите, пожалуйста")).toBeVisible();
});

test("the buyer accepts the work and leaves a review", async ({ browser }) => {
  const page = await signIn(browser, BUYER, PASSWORD, orderUrl);
  await expect(page.getByText("Посмотрите, пожалуйста")).toBeVisible();
  await page.getByRole("button", { name: "Принять работу" }).click();
  await expect(page.getByText("Завершён")).toBeVisible();
  await expect(page.getByText("Выплачено исполнителю")).toBeVisible();

  const review = page.getByRole("form", { name: "Оставить отзыв" });
  await review.getByLabel("Комментарий").fill("Отличная работа");
  await review.getByRole("button", { name: "Отправить" }).click();
  await expect(page.getByText("Спасибо за отзыв!")).toBeVisible();
});

test("the seller sees the earnings and publishes a new gig", async ({ browser }) => {
  const page = await signIn(browser, SELLER, PASSWORD, "/ru/seller/earnings");
  await expect(page.getByText("На удержании")).toBeVisible();

  await page.goto("/ru/seller/gigs/new");
  await page.getByLabel("Название", { exact: true }).fill(gigTitle);
  await page.getByLabel("Категория").selectOption({ label: "Дизайн" });
  await page.getByLabel("Подробное описание").fill("Нарисую иллюстрацию для книги, сайта или упаковки. Обсудим стиль и сроки.");
  await page.getByLabel("Название пакета").fill("Эскиз");
  await page.getByLabel("Что входит").fill("Один эскиз");
  await page.getByLabel("Цена, сом").fill("8000");
  await page.locator("#gig-images").setInputFiles({ name: "illustration.png", mimeType: "image/png", buffer: pngImage() });
  await expect(page.getByRole("img", { name: "Изображение 1" })).toBeVisible();
  await page.getByRole("button", { name: "Сохранить черновик" }).click();

  await expect(page).toHaveURL(/\/ru\/seller\/gigs\?created=1$/);
  const row = page.getByRole("listitem").filter({ hasText: gigTitle });
  await expect(row.getByText("Черновик")).toBeVisible();
  await row.getByRole("button", { name: "Отправить на проверку" }).click();
  await expect(row.getByText("На проверке")).toBeVisible();
});

test("the admin approves the gig and the books balance", async ({ browser }) => {
  const page = await signIn(browser, ADMIN, ADMIN_PASSWORD, "/ru/admin");
  const row = page.getByRole("listitem").filter({ hasText: gigTitle });
  await row.getByRole("button", { name: "Одобрить" }).click();
  await expect(row).toHaveCount(0);

  await page.getByRole("link", { name: "Финансы" }).click();
  await expect(page.getByText("Книги сходятся")).toBeVisible();
  await page.getByRole("link", { name: "Пользователи" }).click();
  await expect(page.getByText(SELLER)).toBeVisible();

  await page.goto(`/ru/search?query=${encodeURIComponent("иллюстрацию")}`);
  const card = page.getByRole("link", { name: new RegExp(gigTitle) });
  await expect(card).toBeVisible();
  // The uploaded picture is the cover, served from our own storage.
  await card.click();
  const cover = page.locator('main img[src*="/api/v1/media/images/"]').first();
  await expect(cover).toBeVisible();
  expect(await cover.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBe(320);
});

test("a dispute ends in a partial refund", async ({ browser }) => {
  const buyer = await signIn(browser, BUYER, PASSWORD);
  const disputed = await orderAndPay(buyer, "Спорный заказ");
  await buyer.getByRole("button", { name: "Открыть спор" }).click();
  await buyer.getByLabel("Опишите проблему").fill("Сделана только половина");
  await buyer.getByRole("button", { name: "Подтвердить" }).click();
  await expect(buyer.getByText("Спор", { exact: true })).toBeVisible();

  const admin = await signIn(browser, ADMIN, ADMIN_PASSWORD, "/ru/admin/disputes");
  const orderId = disputed.split("/").pop() ?? "";
  const card = admin.getByRole("listitem").filter({ hasText: `Заказ №${orderId}` });
  await card.getByLabel("Решение").selectOption("partial");
  // The logo gig costs 3 000 som; half of it goes back.
  await card.getByLabel("Сумма возврата, сом").fill("1500");
  await card.getByLabel("Комментарий к решению").fill("Половина работы");
  await card.getByRole("button", { name: "Решить спор" }).click();
  await expect(card).toHaveCount(0);

  await buyer.reload();
  await expect(buyer.getByText("Частичный возврат")).toBeVisible();
  await admin.getByRole("link", { name: "Финансы" }).click();
  await expect(admin.getByText("Книги сходятся")).toBeVisible();
});
