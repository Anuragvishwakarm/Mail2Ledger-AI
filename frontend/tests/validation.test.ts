import { describe, expect, it } from "vitest";
import { safeNextPath } from "@/lib/safe-next";
import { loginSchema, registerSchema } from "@/lib/validation";

describe("validation", () => {
  it("rejects mismatched registration passwords", () => {
    const result = registerSchema.safeParse({
      full_name: "A",
      email: "a@example.com",
      password: "Str0ng-Passw0rd!",
      password_confirm: "different",
    });
    expect(result.success).toBe(false);
  });

  it("requires a valid email to log in", () => {
    expect(loginSchema.safeParse({ email: "nope", password: "x" }).success).toBe(false);
    expect(loginSchema.safeParse({ email: "a@example.com", password: "x" }).success).toBe(true);
  });
});

describe("safeNextPath", () => {
  it("allows local paths and blocks open redirects", () => {
    expect(safeNextPath("/settings")).toBe("/settings");
    expect(safeNextPath("https://evil.example")).toBe("/dashboard");
    expect(safeNextPath("//evil.example")).toBe("/dashboard");
    expect(safeNextPath("/\\evil.example")).toBe("/dashboard");
    expect(safeNextPath(null)).toBe("/dashboard");
  });
});
