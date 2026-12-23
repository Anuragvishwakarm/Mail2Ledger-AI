"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/text-field";
import { ME_KEY } from "@/hooks/useAuth";
import { safeNextPath } from "@/lib/safe-next";
import { loginSchema, type LoginValues } from "@/lib/validation";
import { ApiError } from "@/services/api";
import { authService } from "@/services/auth";

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const queryClient = useQueryClient();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const user = await authService.login(values);
      queryClient.setQueryData(ME_KEY, user);
      router.replace(safeNextPath(params.get("next")));
      router.refresh();
    } catch (err) {
      setFormError(err instanceof ApiError ? err.message : "Could not reach the server. Please try again.");
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-5">
      {params.get("reset") === "1" && <Alert tone="success">Password updated. Log in with your new password.</Alert>}
      {formError && <Alert tone="error">{formError}</Alert>}
      <TextField label="Email" type="email" autoComplete="email" error={errors.email?.message} {...register("email")} />
      <TextField
        label="Password"
        type="password"
        autoComplete="current-password"
        error={errors.password?.message}
        {...register("password")}
      />
      <div className="flex justify-end">
        <Link href="/forgot-password" className="text-sm font-medium text-indigo-600 hover:text-indigo-700">
          Forgot password?
        </Link>
      </div>
      <Button type="submit" loading={isSubmitting} className="w-full">
        Log in
      </Button>
    </form>
  );
}
