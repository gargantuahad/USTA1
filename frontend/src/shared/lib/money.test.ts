import { describe, expect, it } from "vitest";

import { currencyUnit, formatMoney, parseMoney, toMajor } from "./money";

const plain = (text: string) => text.replace(/[  ]/g, " ");

describe("formatMoney", () => {
  it("shows whole som without decimals, as a word (fonts lack the ⃀ sign)", () => {
    expect(plain(formatMoney(300_000, "KGS", "ru"))).toBe("3 000 сом");
    expect(plain(formatMoney(300_000, "KGS", "ky"))).toBe("3 000 сом");
  });
  it("shows tyiyn only when there are some", () => {
    expect(plain(formatMoney(300_050, "KGS", "ru"))).toBe("3 000,50 сом");
  });
  it("follows the locale", () => {
    expect(plain(formatMoney(300_000, "KGS", "en"))).toBe("KGS 3,000");
  });
  it("uses the platform currency by default and other symbols where fonts have them", () => {
    expect(formatMoney(300_000)).toBe(formatMoney(300_000, "KGS"));
    expect(plain(formatMoney(1_500_000, "KZT", "ru"))).toBe("15 000 ₸");
  });
});

describe("currencyUnit", () => {
  it("names the currency for labels", () => {
    expect(currencyUnit("ru")).toBe("сом");
    expect(currencyUnit("en")).toBe("KGS");
  });
});

describe("parseMoney", () => {
  it.each([
    ["15000", 1_500_000],
    ["3 000 сом", 300_000],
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
