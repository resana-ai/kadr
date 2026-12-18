import { BadgeCheck } from "lucide-react";

export function VerifiedBadge({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-sky/10 px-2 py-0.5 text-xs font-medium text-sky-700 dark:text-sky" title={label}>
      <BadgeCheck className="size-3.5" aria-hidden />
      {label}
    </span>
  );
}
