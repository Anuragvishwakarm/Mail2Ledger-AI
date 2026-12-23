"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/text-field";
import { changePasswordSchema } from "@/lib/validation";
import { ApiError } from "@/services/api";
import { authService } from "@/services/auth";

type Values = z.infer<typeof changePasswordSchema>;

export function ChangePasswordForm() {
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(changePasswordSchema) });

  const onSubmit = handleSubmit(async ({ current_password, new_password }) => {
    setMessage(null);
    try {
      await authService.changePassword({ current_password, new_password });
      reset();
      setMessage({ tone: "success", text: "Password changed." });
    } catch (err) {
      if (err instanceof ApiError) {
        const current = err.fieldError("current_password");
        const next = err.fieldError("new_password");
        if (current) setError("current_password", { message: current });
        if (next) setError("new_password", { message: next });
        if (!current && !next) setMessage({ tone: "error", text: err.message });
      } else {
        setMessage({ tone: "error", text: "Could not reach the server. Please try again." });
      }
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="max-w-md space-y-5">
      {message && <Alert tone={message.tone}>{message.text}</Alert>}
      <TextField
        label="Current password"
        type="password"
        autoComplete="current-password"
        error={errors.current_password?.message}
        {...register("current_password")}
      />
      <TextField
        label="New password"
        type="password"
        autoComplete="new-password"
        error={errors.new_password?.message}
        {...register("new_password")}
      />
      <TextField
        label="Confirm new password"
        type="password"
        autoComplete="new-password"
        error={errors.confirm?.message}
        {...register("confirm")}
      />
      <Button type="submit" loading={isSubmitting}>
        Change password
      </Button>
    </form>
  );
}
