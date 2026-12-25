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
  await chat.getByLabel("Сообщение…").fill("Посмотрите, пожалуйста. Мой номер 0555 123 456");
  await page.locator("#chat-images").setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: pngImage() });
  await expect(chat.getByRole("img", { name: "Изображение 1" })).toBeVisible();
  await chat.getByRole("button", { name: "Отправить" }).click();
  await expect(page.getByText(/Посмотрите, пожалуйста/)).toBeVisible();
  await expect(page.getByText("0555 123 456")).toHaveCount(0);
  await expect(page.getByText(/Контакты скрыты/)).toBeVisible();
  await expect(page.getByRole("img", { name: "Вложение 1" })).toBeVisible();
});

test("the buyer accepts the work and leaves a review", async ({ browser }) => {
  const page = await signIn(browser, BUYER, PASSWORD, orderUrl);
  await expect(page.getByText(/Посмотрите, пожалуйста/)).toBeVisible();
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

test("the admin sends a gig back, the seller fixes it", async ({ browser }) => {
  const admin = await signIn(browser, ADMIN, ADMIN_PASSWORD, "/ru/admin/moderation");
  const queued = admin.getByRole("listitem").filter({ hasText: gigTitle });
  await queued.getByRole("button", { name: "Отклонить" }).click();
  await queued.getByLabel("Причина отклонения").fill("Опишите сроки");
  await queued.getByRole("button", { name: "Подтвердить" }).click();
  await expect(queued).toHaveCount(0);

  const seller = await signIn(browser, SELLER, PASSWORD, "/ru/notifications");
  const notice = seller.getByRole("listitem").filter({ hasText: gigTitle }).first();
  await expect(notice.getByText("Услугу нужно исправить")).toBeVisible();
  await notice.getByRole("link", { name: "Открыть" }).click();
  await expect(seller.getByText("Причина: Опишите сроки")).toBeVisible();
  await seller.getByLabel("Подробное описание").fill("Нарисую иллюстрацию для книги, сайта или упаковки за три дня. Обсудим стиль.");
  await seller.getByRole("button", { name: "Сохранить изменения" }).click();
  await expect(seller.getByText("Изменения сохранены.")).toBeVisible();
  const row = seller.getByRole("listitem").filter({ hasText: gigTitle });
  await row.getByRole("button", { name: "Отправить на проверку" }).click();
  await expect(row.getByText("На проверке")).toBeVisible();
});

test("a buyer reports a gig and the admin closes the report", async ({ browser }) => {
  const buyer = await signIn(browser, BUYER, PASSWORD, "/ru/gigs/1");
  await buyer.getByRole("button", { name: "Пожаловаться", exact: true }).click();
  await buyer.getByLabel("Что не так?").selectOption({ label: "Чужая работа" });
  await buyer.getByLabel(/Подробности/).fill(`Проверка ${gigTitle}`);
  await buyer.getByRole("button", { name: "Отправить" }).click();
  await expect(buyer.getByText("Спасибо, администратор проверит.")).toBeVisible();

  const admin = await signIn(browser, ADMIN, ADMIN_PASSWORD, "/ru/admin/reports");
  const report = admin.getByRole("listitem").filter({ hasText: gigTitle });
  await expect(report.getByText("Чужая работа")).toBeVisible();
  await report.getByLabel(/Что сделано/).fill("Работа своя");
  await report.getByRole("button", { name: "Нарушения нет" }).click();
  await expect(report).toHaveCount(0);
  await admin.getByRole("link", { name: "Журнал" }).click();
  await expect(admin.getByText(/Отклонил жалобу/).first()).toBeVisible();
});

test("the admin approves the gig and the books balance", async ({ browser }) => {
  const page = await signIn(browser, ADMIN, ADMIN_PASSWORD, "/ru/admin/moderation");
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

test("the admin takes a published gig down", async ({ browser }) => {
  const page = await signIn(browser, ADMIN, ADMIN_PASSWORD, "/ru");
  await page.goto(`/ru/search?query=${encodeURIComponent(gigTitle)}`);
  await page.getByRole("link", { name: gigTitle }).click();
  await page.getByRole("button", { name: "Снять с публикации" }).click();
  await page.getByLabel("Причина отклонения").fill("Чужие работы");
  await page.getByRole("button", { name: "Подтвердить" }).click();
  await expect(page.getByRole("button", { name: "Снять с публикации" })).toHaveCount(0);
  await page.goto(`/ru/search?query=${encodeURIComponent(gigTitle)}`);
  await expect(page.getByRole("link", { name: gigTitle })).toHaveCount(0);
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
  await buyer.goto("/ru/notifications");
  await expect(buyer.getByText(/Пояснение администратора: Половина работы/).first()).toBeVisible();
  await admin.getByRole("link", { name: "Финансы" }).click();
  await expect(admin.getByText("Книги сходятся")).toBeVisible();
});
