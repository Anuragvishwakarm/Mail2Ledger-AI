import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError, apiFetch } from "@/services/api";

function json(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("apiFetch", () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    document.cookie = "csrftoken=test-csrf";
  });
  afterEach(() => {
    fetchMock.mockReset();
    vi.unstubAllGlobals();
  });

  it("sends the CSRF header on unsafe requests only", async () => {
    fetchMock.mockImplementation(async () => json(200, { ok: true }));
    await apiFetch("/auth/me/");
    await apiFetch("/auth/me/", { method: "PATCH", body: { full_name: "A" } });
    expect(fetchMock.mock.calls[0][1].headers["X-CSRFToken"]).toBeUndefined();
    expect(fetchMock.mock.calls[1][1].headers["X-CSRFToken"]).toBe("test-csrf");
    expect(fetchMock.mock.calls[1][1].credentials).toBe("same-origin");
  });

  it("refreshes the session once on 401 and retries", async () => {
    fetchMock
      .mockResolvedValueOnce(json(401, { error: { code: "not_authenticated", message: "x", details: {} } }))
      .mockResolvedValueOnce(json(200, { detail: "Session refreshed." }))
      .mockResolvedValueOnce(json(200, { id: 1 }));
    await expect(apiFetch("/auth/me/")).resolves.toEqual({ id: 1 });
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/auth/token/refresh/");
  });

  it("throws ApiError with backend code, message and field errors", async () => {
    fetchMock.mockResolvedValue(
      json(400, {
        error: { code: "validation_error", message: "Taken.", details: { email: ["An account with this email already exists."] } },
      }),
    );
    const err = (await apiFetch("/auth/register/", { method: "POST", body: {} }).catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("validation_error");
    expect(err.fieldError("email")).toBe("An account with this email already exists.");
  });

  it("does not try to refresh when login itself fails", async () => {
    fetchMock.mockResolvedValue(json(401, { error: { code: "x", message: "no", details: {} } }));
    await expect(apiFetch("/auth/login/", { method: "POST", body: {} })).rejects.toBeInstanceOf(ApiError);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
