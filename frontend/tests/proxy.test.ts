import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { proxy } from "@/proxy";

function req(path: string, session = false) {
  const r = new NextRequest(new URL(path, "http://app.test"));
  if (session) r.cookies.set("m2l_session", "1");
  return r;
}

describe("route guard", () => {
  it("sends logged-out visitors to /login with the page they wanted", () => {
    const res = proxy(req("/settings"));
    expect(res.headers.get("location")).toBe("http://app.test/login?next=%2Fsettings");
  });

  it("lets logged-out visitors see auth pages", () => {
    expect(proxy(req("/register")).headers.get("location")).toBeNull();
  });

  it("sends logged-in users from /login to the dashboard", () => {
    expect(proxy(req("/login", true)).headers.get("location")).toBe("http://app.test/dashboard");
  });

  it("lets logged-in users through", () => {
    expect(proxy(req("/dashboard", true)).headers.get("location")).toBeNull();
  });
});
