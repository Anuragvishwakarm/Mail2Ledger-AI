import type { LoginInput, RegisterInput, User } from "@/types/api";
import { apiFetch } from "./api";

export const authService = {
  me: () => apiFetch<User>("/auth/me/"),
  login: (input: LoginInput) => apiFetch<User>("/auth/login/", { method: "POST", body: input }),
  register: (input: RegisterInput) => apiFetch<User>("/auth/register/", { method: "POST", body: input }),
  logout: () => apiFetch<void>("/auth/logout/", { method: "POST" }),
  updateProfile: (input: { full_name: string }) => apiFetch<User>("/auth/me/", { method: "PATCH", body: input }),
  changePassword: (input: { current_password: string; new_password: string }) =>
    apiFetch<void>("/auth/password/change/", { method: "POST", body: input }),
  requestPasswordReset: (email: string) =>
    apiFetch<{ detail: string }>("/auth/password/reset/", { method: "POST", body: { email } }),
  confirmPasswordReset: (input: { uid: string; token: string; new_password: string }) =>
    apiFetch<void>("/auth/password/reset/confirm/", { method: "POST", body: input }),
};
