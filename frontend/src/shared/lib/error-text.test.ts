import { describe, expect, it } from "vitest";

import { ApiError } from "../api/errors";
import ru from "../i18n/dictionaries/ru";
import { errorText } from "./error-text";

describe("errorText", () => {
  it("translates rate limits", () => {
    expect(errorText(new ApiError("Too many requests, try again later", 429), ru)).toBe(ru.common.tooManyRequests);
  });
  it("keeps other API messages", () => {
    expect(errorText(new ApiError("Email already registered", 400), ru)).toBe("Email already registered");
  });
  it("is empty without an error", () => {
    expect(errorText(null, ru)).toBeUndefined();
  });
});
