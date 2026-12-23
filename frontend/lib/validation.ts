import { z } from "zod";

// Client-side checks give quick feedback. The backend re-validates everything.

export const loginSchema = z.object({
  email: z.email("Enter a valid email address."),
  password: z.string().min(1, "Enter your password."),
});

const password = z.string().min(10, "Use at least 10 characters.");

export const registerSchema = z
  .object({
    full_name: z.string().trim().min(1, "Enter your full name.").max(150),
    email: z.email("Enter a valid email address."),
    password,
    password_confirm: z.string(),
  })
  .refine((v) => v.password === v.password_confirm, {
    path: ["password_confirm"],
    message: "Passwords do not match.",
  });

export const forgotPasswordSchema = z.object({
  email: z.email("Enter a valid email address."),
});

export const resetPasswordSchema = z
  .object({ new_password: password, confirm: z.string() })
  .refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords do not match." });

export const profileSchema = z.object({
  full_name: z.string().trim().min(1, "Enter your full name.").max(150),
});

export const changePasswordSchema = z
  .object({ current_password: z.string().min(1, "Enter your current password."), new_password: password, confirm: z.string() })
  .refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "Passwords do not match." });

export type LoginValues = z.infer<typeof loginSchema>;
export type RegisterValues = z.infer<typeof registerSchema>;
