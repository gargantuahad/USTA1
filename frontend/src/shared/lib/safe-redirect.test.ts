import { describe, expect, it } from "vitest";

import { safeRedirect } from "./safe-redirect";

describe("safeRedirect", () => {
  it("keeps same-site paths", () => {
    expect(safeRedirect("/ru/orders/5?x=1", "/")).toBe("/ru/orders/5?x=1");
  });
  it.each(["https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)", "", null, undefined])(
    "refuses %s",
    (target) => {
      expect(safeRedirect(target, "/ru")).toBe("/ru");
    },
  );
});
