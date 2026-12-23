"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/text-field";
import { resetPasswordSchema } from "@/lib/validation";
import { ApiError } from "@/services/api";
import { authService } from "@/services/auth";

export function ResetPasswordForm() {
  const params = useSearchParams();
  const router = useRouter();
  const uid = params.get("uid") ?? "";
  const token = params.get("token") ?? "";
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof resetPasswordSchema>>({ resolver: zodResolver(resetPasswordSchema) });

  if (!uid || !token) return <Alert tone="error">This reset link is incomplete. Please request a new one.</Alert>;

  const onSubmit = handleSubmit(async ({ new_password }) => {
    setFormError(null);
    try {
      await authService.confirmPasswordReset({ uid, token, new_password });
      router.replace("/login?reset=1");
    } catch (err) {
      if (err instanceof ApiError && err.fieldError("new_password")) {
        setError("new_password", { message: err.fieldError("new_password") });
      } else {
        setFormError(err instanceof ApiError ? err.message : "Could not reach the server. Please try again.");
      }
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-5">
      {formError && <Alert tone="error">{formError}</Alert>}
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
      <Button type="submit" loading={isSubmitting} className="w-full">
        Set new password
      </Button>
    </form>
  );
}
