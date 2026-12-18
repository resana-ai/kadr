"use client";

import { Spinner } from "@resana/ui/spinner";
import { cn } from "@resana/ui/cn";
import type { ReactNode } from "react";
import { useFormStatus } from "react-dom";

export function SubmitButton({
  children,
  pendingLabel,
  className,
  variant = "brand",
  name,
  value,
  disabled,
}: {
  children: ReactNode;
  pendingLabel?: string;
  className?: string;
  variant?: "brand" | "outline" | "danger";
  name?: string;
  value?: string;
  disabled?: boolean;
}) {
  const { pending } = useFormStatus();
  const styles = {
    brand: "btn-brand h-11 px-5",
    outline: "inline-flex h-11 items-center justify-center gap-2 rounded-control border border-line bg-surface px-5 font-medium hover:bg-surface-2",
    danger: "inline-flex h-11 items-center justify-center gap-2 rounded-control bg-red-copper px-5 font-medium text-white hover:brightness-110",
  }[variant];
  return (
    <button type="submit" name={name} value={value} disabled={pending || disabled} aria-busy={pending} className={cn(styles, "disabled:opacity-60", className)}>
      {pending ? <Spinner className="size-4" label={pendingLabel ?? ""} /> : null}
      {pending && pendingLabel ? pendingLabel : children}
    </button>
  );
}
