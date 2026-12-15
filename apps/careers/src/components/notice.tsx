import { CheckCircle2, CircleAlert } from "lucide-react";
import type { ReactNode } from "react";

export function Notice({ tone, children }: { tone: "success" | "error" | "info"; children: ReactNode }) {
  const styles = {
    success: "border-success/30 bg-success/10 text-success-700 dark:text-success",
    error: "border-red-copper/30 bg-red-copper/10 text-danger-700 dark:text-red-copper",
    info: "border-sky/30 bg-sky/10 text-sky-700 dark:text-sky",
  }[tone];
  const Icon = tone === "error" ? CircleAlert : CheckCircle2;
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`flex items-start gap-2 rounded-xl border px-4 py-3 text-sm ${styles}`}>
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div>{children}</div>
    </div>
  );
}
