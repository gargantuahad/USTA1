import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { getDictionary } from "@/shared/i18n";

import { notificationText } from "./text";

const ru = getDictionary("ru");
const base = { title: "Title", message: "Message" };

describe("notificationText", () => {
  it("fills in the data", () => {
    const refund = notificationText({ ...base, type: "refund_sent", params: { order: 5, amount: 150000, currency: "KGS" } }, ru, "ru");
    expect(refund.text.replace(/\s/g, " ")).toBe("Мы вернули 1 500 сом за заказ №5.");
    const dispute = notificationText({ ...base, type: "dispute_resolved", params: { order: 5, outcome: "refund", reason: "Работа не сдана" } }, ru, "ru");
    expect(dispute.text).toContain("деньги возвращены заказчику");
    expect(dispute.text).toContain("Работа не сдана");
    const report = notificationText({ ...base, type: "report_to_review", params: { reason: "copied" } }, ru, "ru");
    expect(report.text).toBe("Причина: Чужая работа");
  });
  it("falls back to the API's text", () => {
    expect(notificationText({ ...base, type: "something_new", params: {} }, ru, "ru")).toEqual({ title: "Title", text: "Message" });
    expect(notificationText({ ...base, type: "refund_sent", params: {} }, ru, "ru").text).toBe("Message");
  });
  it("knows every kind the API sends, with the data its text needs", () => {
    const dir = join(process.cwd(), "../backend/app");
    const source = readdirSync(dir, { recursive: true, encoding: "utf8" })
      .filter((name) => name.endsWith(".py"))
      .map((name) => readFileSync(join(dir, name), "utf8"))
      .join("\n");
    for (const type of Object.keys(ru.notifications.types)) expect(source).toContain(`"${type}"`);
    const sent = [...source.matchAll(/\bnotify\([^)]*?\btype="(\w+)"/g), ...source.matchAll(/_notify_order\(\s*db,\s*order,\s*[\w.]+,\s*"(\w+)"/g)];
    expect(sent.length).toBeGreaterThan(15);
    for (const [, type] of sent) expect(ru.notifications.types).toHaveProperty(type ?? "");
  });
});
