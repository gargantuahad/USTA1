import { describe, expect, it } from "vitest";

import { splitList } from "./index";

describe("splitList", () => {
  it("trims, drops empties and duplicates", () => {
    expect(splitList(" логотип, брендинг,,логотип ", /,/)).toEqual(["логотип", "брендинг"]);
    expect(splitList("https://a\n\n https://b \n", /\n/)).toEqual(["https://a", "https://b"]);
  });
});
