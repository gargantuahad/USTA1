import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import { ApiError } from "../api/errors";
import en from "../i18n/dictionaries/en";
import ky from "../i18n/dictionaries/ky";
import ru from "../i18n/dictionaries/ru";
import { errorText } from "./error-text";

describe("errorText", () => {
  it("translates rate limits", () => {
    expect(errorText(new ApiError("Too many requests, try again later", 429), ru)).toBe(ru.common.tooManyRequests);
  });
  it("translates API messages, with and without variable parts", () => {
    expect(errorText(new ApiError("Cannot buy your own gig", 400), ru)).toBe("Нельзя заказать собственную услугу.");
    expect(errorText(new ApiError("Cannot request revision an order that is completed", 409), ru)).toMatch(/Обновите/);
    expect(errorText(new ApiError("Email already registered", 400), en)).toBe("Email already registered");
  });
  it("keeps messages it does not know, and hides technical ones", () => {
    expect(errorText(new ApiError("Something new", 400), ru)).toBe("Something new");
    expect(errorText(new ApiError("title: String should have at least 5 characters", 422), ru)).toBe(ru.common.checkFields);
    expect(errorText(new TypeError("Failed to fetch"), ru)).toBe(ru.common.error);
  });
  it("is empty without an error", () => {
    expect(errorText(null, ru)).toBeUndefined();
  });
});

// Messages people cannot meet through the site: wrong calls, machine endpoints, admin-only races.
const NOT_SHOWN = [
  "Error not found",
  "Invalid receiver",
  "Invalid refresh token",
  "Invalid webhook: ",
  "Message not found",
  "Moderators use the admin endpoints",
  "Not a CSP report",
  "Not authorized to update this review",
  "Notification not found",
  "Only buyer can leave review",
  "Only seller can respond to review",
  "Only the buyer can edit requirements",
  "Package type ",
  "Profile not found",
  "Refresh token not found",
  "Requirements can no longer be changed",
  "Response already exists",
  "Review not found",
  "Seller not found",
  "Too many requests, try again later",
  "Unknown provider",
  "User is not a seller",
  "Admins resolve disputes; they do not open them",
  "No captured payment to refund",
  "Not a party to this order",
];

function pythonFiles(dir: string): string[] {
  return readdirSync(dir, { recursive: true, encoding: "utf8" })
    .filter((name) => name.endsWith(".py"))
    .map((name) => join(dir, name));
}

describe("translations of API messages", () => {
  it.each([["ru", ru] as const, ["ky", ky] as const])("cover the backend's messages in %s", (_, t) => {
    const source = pythonFiles(join(process.cwd(), "../backend/app")).map((file) => readFileSync(file, "utf8")).join("\n");
    const found = [...source.matchAll(/(?:detail=|(?:Order|Media|Checkout)Error\(\s*)f?"([^"]+)"/g)].map((match) => match[1] ?? "");
    expect(found.length).toBeGreaterThan(50);
    const missing = found
      .filter((text) => !NOT_SHOWN.some((skip) => text.startsWith(skip)))
      // Fill the f-string's {parts} with a word, as the API would.
      .map((text) => text.replace(/\{[^}]+\}/g, "word"))
      .filter((text) => errorText(new ApiError(text, 400), t) === text);
    expect([...new Set(missing)]).toEqual([]);
  });
});
