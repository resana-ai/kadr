import { cn } from "./cn";
import { formatNumber, type Locale } from "./jalali";

export const CHART_COLORS = ["#38BDF8", "#FF9A4D", "#8B5CF6", "#FF5C47", "#7DD3FC", "#FFC394", "#B9A0FA", "#FF9D90"];

export interface BarDatum {
  label: string;
  value: number;
  hint?: string;
}

export function BarList({
  data,
  locale = "en",
  className,
  valueSuffix = "",
}: {
  data: BarDatum[];
  locale?: Locale;
  className?: string;
  valueSuffix?: string;
}) {
  const max = Math.max(...data.map((d) => d.value), 1);
  return (
    <ul className={cn("flex flex-col gap-3", className)}>
      {data.map((d, index) => (
        <li key={d.label} className="grid grid-cols-[minmax(6rem,10rem)_1fr_auto] items-center gap-3 text-sm">
          <span className="truncate text-muted" title={d.label}>
            {d.label}
          </span>
          <span className="h-2.5 overflow-hidden rounded-full bg-fg/5">
            <span
              className="motion-bar block h-full rounded-full"
              style={{ width: `${(d.value / max) * 100}%`, background: "var(--accent)", opacity: Math.max(1 - index * 0.12, 0.45), animationDelay: `${120 + index * 70}ms` }}
            />
          </span>
          <span className="tabular-nums font-semibold">
            {formatNumber(d.value, locale)}
            {valueSuffix}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function Funnel({
  steps,
  locale = "en",
  label,
}: {
  steps: { label: string; count: number; conversion?: number | null }[];
  locale?: Locale;
  label: string;
}) {
  const max = Math.max(...steps.map((s) => s.count), 1);
  return (
    <figure aria-label={label} className="flex flex-col gap-2">
      {steps.map((step, index) => {
        const share = Math.round((step.count / max) * 1000) / 10;
        return (
          <div key={step.label} className="flex items-center gap-3">
            <span className="w-28 shrink-0 truncate text-sm text-muted">{step.label}</span>
            <div className="min-w-0 flex-1 pe-12">
              <div className="relative h-9">
                {step.count > 0 ? (
                  <div
                    aria-hidden
                    data-bar
                    className="motion-bar absolute inset-y-0 start-0 rounded-e-md rounded-s-sm transition-[width] duration-300"
                    style={{
                      width: `${share}%`,
                      minWidth: 3,
                      background: "var(--accent)",
                      opacity: Math.max(1 - index * 0.14, 0.4),
                      animationDelay: `${120 + index * 80}ms`,
                    }}
                  />
                ) : null}
                <span className="absolute top-1/2 -translate-y-1/2 ps-2 text-sm font-semibold tabular-nums" style={{ insetInlineStart: `${share}%` }}>
                  {formatNumber(step.count, locale)}
                </span>
              </div>
            </div>
            <span className="w-14 shrink-0 text-end text-xs tabular-nums text-muted">
              {step.conversion != null ? `${formatNumber(Math.round(step.conversion * 100), locale)}${locale === "fa" ? "٪" : "%"}` : ""}
            </span>
          </div>
        );
      })}
    </figure>
  );
}

export function Sparkline({ values, className, label }: { values: number[]; className?: string; label: string }) {
  const width = 120;
  const height = 36;
  const max = Math.max(...values, 1);
  const step = values.length > 1 ? width / (values.length - 1) : width;
  const points = values.map((v, i) => `${(i * step).toFixed(1)},${(height - (v / max) * (height - 4) - 2).toFixed(1)}`);
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className={cn("h-9 w-30", className)} role="img" aria-label={label}>
      <defs>
        <linearGradient id="spark" x1="0" x2="1" y1="0" y2="0">
          <stop offset="0" stopColor="#FF9A4D" />
          <stop offset="0.5" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#38BDF8" />
        </linearGradient>
      </defs>
      <polyline points={points.join(" ")} fill="none" stroke="url(#spark)" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Donut({
  data,
  label,
  size = 140,
  locale = "en",
}: {
  data: { label: string; value: number }[];
  label: string;
  size?: number;
  locale?: Locale;
}) {
  const total = data.reduce((sum, d) => sum + d.value, 0) || 1;
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  let offset = 0;
  return (
    <figure className="flex items-center gap-5" aria-label={label}>
      <svg viewBox="0 0 100 100" width={size} height={size} role="img" aria-label={label} className="-rotate-90">
        <circle cx="50" cy="50" r={radius} fill="none" stroke="currentColor" strokeOpacity="0.08" strokeWidth="12" />
        {data.map((d, index) => {
          const length = (d.value / total) * circumference;
          const node = (
            <circle
              key={d.label}
              cx="50"
              cy="50"
              r={radius}
              fill="none"
              stroke={CHART_COLORS[index % CHART_COLORS.length]}
              strokeWidth="12"
              strokeDasharray={`${length} ${circumference - length}`}
              strokeDashoffset={-offset}
              strokeLinecap="butt"
            />
          );
          offset += length;
          return node;
        })}
      </svg>
      <figcaption className="flex flex-col gap-1.5 text-sm">
        {data.map((d, index) => (
          <span key={d.label} className="flex items-center gap-2">
            <span className="size-2.5 rounded-full" style={{ background: CHART_COLORS[index % CHART_COLORS.length] }} aria-hidden />
            <span className="text-muted">{d.label}</span>
            <span className="tabular-nums font-semibold">{formatNumber(d.value, locale)}</span>
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
