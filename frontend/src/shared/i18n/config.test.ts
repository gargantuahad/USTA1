import { describe, expect, it } from "vitest";

import { fmt, isLocale, localePath, matchLocale } from "./config";
import en from "./dictionaries/en";
import ky from "./dictionaries/ky";
import ru from "./dictionaries/ru";

describe("matchLocale", () => {
  it.each([
    ["ky-KG,ky;q=0.9,ru;q=0.8", "ky"],
    ["kk-KZ,kk;q=0.9", "ru"],
    ["en-US,en;q=0.9", "en"],
    ["de-DE,en;q=0.5,ru;q=0.7", "ru"],
    ["fr", "ru"],
    [null, "ru"],
  ])("%s -> %s", (header, expected) => {
    expect(matchLocale(header)).toBe(expected);
  });
});

describe("helpers", () => {
  it("builds locale paths", () => {
    expect(localePath("ky", "/gigs/5")).toBe("/ky/gigs/5");
    expect(localePath("ru", "/")).toBe("/ru");
  });
  it("fills placeholders and leaves unknown ones", () => {
    expect(fmt("Заказ №{id} {x}", { id: 7 })).toBe("Заказ №7 {x}");
  });
  it("knows its locales", () => {
    expect(isLocale("ky")).toBe(true);
    expect(isLocale("de")).toBe(false);
  });
});

/** Every dictionary has the same keys and keeps the same {placeholders}. English needs no
 * translations of the API's messages. */
function entries(value: unknown, prefix = ""): [string, string][] {
  if (typeof value === "string") return [[prefix, value]];
  return Object.entries(value as Record<string, unknown>).flatMap(([key, child]) =>
    entries(child, prefix ? `${prefix}.${key}` : key),
  );
}
const placeholders = (text: string) => [...text.matchAll(/\{(\w+)\}/g)].map((match) => match[1]).sort();

describe.each([
  ["en", en],
  ["ky", ky],
])("%s dictionary", (_, dictionary) => {
  const source = new Map(entries(dictionary === en ? { ...ru, apiErrors: {} } : ru));
  const target = new Map(entries(dictionary));
  it("has every key", () => {
    expect([...target.keys()].sort()).toEqual([...source.keys()].sort());
  });
  it("keeps placeholders and has no empty strings", () => {
    for (const [key, text] of source) {
      expect(placeholders(target.get(key) ?? ""), key).toEqual(placeholders(text));
      expect(target.get(key)?.trim(), key).toBeTruthy();
    }
  });
});
