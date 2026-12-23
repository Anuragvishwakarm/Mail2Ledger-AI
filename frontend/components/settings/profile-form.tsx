"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { TextField } from "@/components/ui/text-field";
import { ME_KEY } from "@/hooks/useAuth";
import { profileSchema } from "@/lib/validation";
import { ApiError } from "@/services/api";
import { authService } from "@/services/auth";
import type { User } from "@/types/api";

export function ProfileForm({ user }: { user: User }) {
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<z.infer<typeof profileSchema>>({
    resolver: zodResolver(profileSchema),
    defaultValues: { full_name: user.full_name },
  });

  const onSubmit = handleSubmit(async (values) => {
    setMessage(null);
    try {
      const updated = await authService.updateProfile(values);
      queryClient.setQueryData(ME_KEY, updated);
      setMessage({ tone: "success", text: "Profile saved." });
    } catch (err) {
      setMessage({ tone: "error", text: err instanceof ApiError ? err.message : "Could not save. Please try again." });
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="max-w-md space-y-5">
      {message && <Alert tone={message.tone}>{message.text}</Alert>}
      <TextField label="Full name" autoComplete="name" error={errors.full_name?.message} {...register("full_name")} />
      <TextField label="Email" type="email" value={user.email} disabled readOnly />
      <Button type="submit" loading={isSubmitting}>
        Save profile
      </Button>
    </form>
  );
}
