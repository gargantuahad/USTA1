import { describe, expect, it } from "vitest";

import { formatMoney, parseMoney, toMajor } from "./money";

const plain = (text: string) => text.replace(/[  ]/g, " ");

describe("formatMoney", () => {
  it("shows whole tenge without decimals", () => {
    expect(plain(formatMoney(1_500_000, "KZT", "ru"))).toBe("15 000 ₸");
  });
  it("shows tiyn only when there are some", () => {
    expect(plain(formatMoney(1_500_050, "KZT", "ru"))).toBe("15 000,50 ₸");
  });
  it("follows the locale", () => {
    expect(plain(formatMoney(1_500_000, "KZT", "en"))).toBe("₸15,000");
  });
});

describe("parseMoney", () => {
  it.each([
    ["15000", 1_500_000],
    ["15 000", 1_500_000],
    ["15000,5", 1_500_050],
    ["15000.55", 1_500_055],
    ["0", 0],
  ])("parses %s", (input, expected) => {
    expect(parseMoney(input)).toBe(expected);
  });
  it.each(["", "abc", "-5", "1.234", "1e5"])("rejects %s", (input) => {
    expect(parseMoney(input)).toBeNull();
  });
  it("round-trips with toMajor", () => {
    expect(parseMoney(toMajor(1_500_050))).toBe(1_500_050);
  });
});
