import { describe, expect, it } from "vitest";
import { mapBackendError } from "@/lib/errors";

describe("mapBackendError", () => {
  it("maps 401 to a safe admin-access message without echoing the body", () => {
    const err = new Error(
      'API 401: {"detail":"Administrator access denied","stack":"secret-internal"}',
    );
    const msg = mapBackendError(err);
    expect(msg).toBe("Administrator access denied. Unlock with a valid admin token.");
    expect(msg).not.toContain("secret-internal");
    expect(msg).not.toContain("Administrator access denied\"");
  });

  it("maps 422 to a field-correction message", () => {
    expect(mapBackendError(new Error("API 422: ..."))).toBe(
      "Please correct the highlighted fields and try again.",
    );
  });

  it("maps 503 to an unavailable message", () => {
    expect(mapBackendError(new Error("API 503: encryption disabled"))).toBe(
      "This feature is currently unavailable. Contact your administrator.",
    );
  });

  it("maps network TypeErrors to a connection message", () => {
    expect(mapBackendError(new TypeError("Failed to fetch"))).toBe(
      "Network error. Check your connection and try again.",
    );
  });

  it("never leaks raw backend exception text", () => {
    const raw =
      'API 500: {"error":"internal","detail":"relation \\"ai_provider\\" does not exist"}';
    expect(mapBackendError(new Error(raw))).not.toContain("ai_provider");
    expect(mapBackendError(new Error(raw))).not.toContain("relation");
  });

  it("handles unknown shapes safely", () => {
    expect(typeof mapBackendError(undefined)).toBe("string");
    expect(typeof mapBackendError({})).toBe("string");
  });
});
