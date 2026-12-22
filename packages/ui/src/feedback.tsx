import type { CSSProperties, HTMLAttributes, ReactNode } from "react";
import { cn } from "./cn";
import { IconTile } from "./icon-tile";
import type { IllustrationName } from "./illustration";
import { formatNumber, type Locale } from "./jalali";
import { DeviceArt } from "./iso/device-art";
import type { Device } from "./iso/devices";
import { wordsOf } from "./section-title";
import { topicDevice } from "./topics";

export function Skeleton({ className, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return <div aria-hidden className={cn("skeleton-shimmer rounded-lg", className)} {...rest} />;
}

const drawn: Partial<Record<IllustrationName, Device>> = {
  calendar: "meeting", search: "search", people: "people", document: "review", chart: "metrics", plane: "mail", shield: "shield", spark: "agent",
};

export function EmptyState({
  title,
  heading: Heading = "h3",
  description,
  action,
  art,
  device,
  className,
}: {
  title: ReactNode;
  heading?: "h1" | "h3";
  description?: ReactNode;
  action?: ReactNode;
  art?: IllustrationName;
  device?: Device;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-center justify-center gap-3 px-6 py-12 text-center", className)}>
      <DeviceArt device={device ?? topicDevice(wordsOf(title)) ?? (art && drawn[art]) ?? "board"} />
      <Heading className="text-base font-semibold">{title}</Heading>
      {description ? <p className="max-w-sm text-pretty text-sm text-muted">{description}</p> : null}
      {action ? <div className="mt-2 flex flex-wrap justify-center gap-2">{action}</div> : null}
    </div>
  );
}

export function CountUp({ value, locale = "en", className }: { value: number; locale?: Locale; className?: string }) {
  const text = formatNumber(value, locale);
  if (!Number.isInteger(value) || value < 1 || value > 999) return <span className={className}>{text}</span>;
  return (
    <span className={cn("count-up", className)} data-digits={locale} style={{ "--count-to": value } as CSSProperties}>
      <span className="sr-only">{text}</span>
      <span aria-hidden className="count-up-digits" />
    </span>
  );
}

export function ErrorState({ title, description, action }: { title: ReactNode; description?: ReactNode; action?: ReactNode }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-2 rounded-card border border-red-copper/30 bg-red-copper/5 px-6 py-10 text-center">
      <h3 className="text-base font-bold text-danger-700 dark:text-red-copper">{title}</h3>
      {description ? <p className="max-w-md text-sm text-muted">{description}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}

export function Progress({ value, label, className }: { value: number; label: string; className?: string }) {
  const clamped = Math.min(Math.max(value, 0), 100);
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(clamped)}
      className={cn("h-2 overflow-hidden rounded-full bg-fg/8", className)}
    >
      <div className="motion-bar h-full rounded-full bg-flow transition-[width] duration-300" style={{ width: `${clamped}%` }} />
    </div>
  );
}

export function Kbd({ children }: { children: ReactNode }) {
  return (
    <kbd className="inline-flex h-5 min-w-5 items-center justify-center rounded-md border border-line bg-surface-2 px-1 font-latin text-[0.6875rem] font-medium text-muted shadow-[inset_0_-1px_0_var(--line)]">
      {children}
    </kbd>
  );
}

function luminance(hex: string): number | null {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return null;
  const value = match[1] as string;
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(value.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

const AVATAR_TONES = [
  "#6d28d9",
  "var(--color-sky-700)",
  "var(--color-copper-700)",
  "var(--color-success-700)",
  "var(--color-danger-700)",
  "var(--color-ink-700)",
];

function toneFor(name: string): string {
  let hash = 0;
  for (const ch of name) hash = (hash * 31 + (ch.codePointAt(0) ?? 0)) >>> 0;
  return AVATAR_TONES[hash % AVATAR_TONES.length] as string;
}

export function Avatar({ name, color, size = 32, className }: { name: string; color?: string | null; size?: number; className?: string }) {
  const light = color ? (luminance(color) ?? 0) > 0.18 : false;
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => (part[0] ?? "").toLocaleUpperCase())
    .join("");
  return (
    <span
      aria-hidden
      className={cn(
        "inline-grid shrink-0 select-none place-items-center rounded-full font-bold ring-2 ring-surface",
        light ? "text-ink-950" : "text-white",
        className,
      )}
      style={{ width: size, height: size, fontSize: Math.max(size * 0.38, 10), background: color ?? toneFor(name.trim()) }}
    >
      {initials}
    </span>
  );
}

const LEDGER_COLUMNS = { 2: "", 3: "lg:grid-cols-3", 4: "lg:grid-cols-4", 5: "lg:grid-cols-5" } as const;

export function Ledger({ columns = 4, className, children }: { columns?: 2 | 3 | 4 | 5; className?: string; children: ReactNode }) {
  return (
    <div className={cn("overflow-hidden rounded-card border border-line bg-surface", className)}>
      <ul className={cn("-mb-px -me-px grid grid-cols-2", LEDGER_COLUMNS[columns])}>{children}</ul>
    </div>
  );
}

export function LedgerCell({ className, children }: { className?: string; children: ReactNode }) {
  return <li className={cn("border-b border-e border-line", className)}>{children}</li>;
}

export function LedgerFigure({
  label,
  value,
  hint,
  icon,
  dim = false,
}: {
  label: ReactNode;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
  dim?: boolean;
}) {
  return (
    <span className="flex h-full flex-col gap-3 p-5">
      <span className="flex items-start justify-between gap-2">
        <span className="eyebrow text-muted">{label}</span>
        {icon ? (
          <IconTile size="sm" soft>
            {icon}
          </IconTile>
        ) : null}
      </span>
      <span className={cn("text-[2.25rem] font-semibold leading-none tracking-[-0.035em] tabular-nums", dim && "text-fg/50")}>{value}</span>
      {hint ? <span className="text-xs text-muted">{hint}</span> : null}
    </span>
  );
}

export function Stat({ label, value, hint, tone = "neutral" }: { label: ReactNode; value: ReactNode; hint?: ReactNode; tone?: "neutral" | "flow" }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-xs font-medium text-muted">{label}</span>
      <span className={cn("text-2xl font-semibold tabular-nums tracking-tight", tone === "flow" && "text-flow")}>{value}</span>
      {hint ? <span className="text-xs text-muted">{hint}</span> : null}
    </div>
  );
}
