import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { LoginForm } from "@/components/auth/login-form";
import { RegisterForm } from "@/components/auth/register-form";
import { ApiError } from "@/services/api";
import { authService } from "@/services/auth";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, refresh: vi.fn() }),
  useSearchParams: () => new URLSearchParams("next=/settings"),
}));
vi.mock("@/services/auth", () => ({ authService: { login: vi.fn(), register: vi.fn() } }));

function wrap(ui: ReactNode) {
  return render(<QueryClientProvider client={new QueryClient()}>{ui}</QueryClientProvider>);
}

beforeEach(() => vi.clearAllMocks());

describe("LoginForm", () => {
  it("shows validation errors without calling the API", async () => {
    wrap(<LoginForm />);
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByText("Enter a valid email address.")).toBeInTheDocument();
    expect(authService.login).not.toHaveBeenCalled();
  });

  it("shows the backend error on bad credentials", async () => {
    vi.mocked(authService.login).mockRejectedValue(
      new ApiError(400, { error: { code: "validation_error", message: "Invalid email or password.", details: {} } }),
    );
    wrap(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "wrong");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid email or password.");
  });

  it("goes to the requested page after login", async () => {
    vi.mocked(authService.login).mockResolvedValue({ id: 1, full_name: "A", email: "a@example.com", created_at: "" });
    wrap(<LoginForm />);
    await userEvent.type(screen.getByLabelText("Email"), "a@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "right");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));
    await vi.waitFor(() => expect(replace).toHaveBeenCalledWith("/settings"));
  });
});

describe("RegisterForm", () => {
  it("maps backend field errors onto the form", async () => {
    vi.mocked(authService.register).mockRejectedValue(
      new ApiError(400, {
        error: { code: "validation_error", message: "x", details: { email: ["An account with this email already exists."] } },
      }),
    );
    wrap(<RegisterForm />);
    await userEvent.type(screen.getByLabelText("Full name"), "Bob");
    await userEvent.type(screen.getByLabelText("Email"), "bob@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Str0ng-Passw0rd!");
    await userEvent.type(screen.getByLabelText("Confirm password"), "Str0ng-Passw0rd!");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("An account with this email already exists.")).toBeInTheDocument();
  });
});
