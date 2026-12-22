import type { HTMLAttributes } from "react";
import { cn } from "./cn";

export type BadgeTone = "neutral" | "sky" | "copper" | "violet" | "success" | "danger" | "ink";

const tones: Record<BadgeTone, string> = {
  neutral: "bg-fg/5 text-fg/80 ring-line",
  sky: "bg-sky/12 text-sky-700 ring-sky/25 dark:text-sky",
  copper: "bg-copper/15 text-copper-700 ring-copper/30 dark:text-copper",
  violet: "bg-violet/12 text-violet-700 ring-violet/25 dark:text-violet",
  success: "bg-success/12 text-success-700 ring-success/25 dark:text-success",
  danger: "bg-red-copper/12 text-danger-700 ring-red-copper/30 dark:text-red-copper",
  ink: "bg-ink-950 text-white ring-transparent dark:bg-ink-100 dark:text-ink-950",
};

export function Badge({
  tone = "neutral",
  className,
  ...rest
}: HTMLAttributes<HTMLSpanElement> & { tone?: BadgeTone }) {
  return (
    <span
      className={cn(
        "inline-flex h-[1.375rem] items-center gap-1 whitespace-nowrap rounded-[0.4375rem] px-2 text-xs font-semibold ring-1 ring-inset",
        tones[tone],
        className,
      )}
      {...rest}
    />
  );
}
