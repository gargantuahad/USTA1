type ValidationIssue = { loc?: (string | number)[]; msg?: string };

/** A readable message from an API error body. FastAPI sends {detail: string} for most errors
 * and {detail: [{loc, msg}, ...]} for validation errors. */
export function errorMessage(error: unknown, fallback: string): string {
  if (!error || typeof error !== "object" || !("detail" in error)) return fallback;
  const { detail } = error as { detail: unknown };
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const issues = (detail as ValidationIssue[])
      .map((issue) => {
        const field = issue.loc?.filter((part) => part !== "body").join(".");
        return field ? `${field}: ${issue.msg ?? ""}` : (issue.msg ?? "");
      })
      .filter(Boolean);
    if (issues.length) return issues.join("; ");
  }
  return fallback;
}

/** Thrown by unwrap() so TanStack Query sees failed requests as errors. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** openapi-fetch returns {data, error, response}; turn that into data or a thrown ApiError. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }, fallback = "Request failed"): T {
  if (result.error !== undefined || !result.response.ok) {
    throw new ApiError(errorMessage(result.error, fallback), result.response.status);
  }
  return result.data as T;
}
