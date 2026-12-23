import "server-only";
import { AiExplain, AiInsight, type AiInsightProps, type AiItem, type AiLabelOption, AiSort } from "@resana/ui/ai";
import type { ReactNode } from "react";
import { copilotUrl } from "@/lib/copilot";

const LIMIT = 12_000;

function lang(locale: string): "fa" | "en" {
  return locale === "fa" ? "fa" : "en";
}

export function fit(context: Record<string, unknown>): Record<string, unknown> {
  let size = JSON.stringify(context).length;
  if (size <= LIMIT) return context;
  const out: Record<string, unknown> = { ...context };
  const lists = Object.entries(out)
    .filter((entry): entry is [string, unknown[]] => Array.isArray(entry[1]))
    .sort((a, b) => JSON.stringify(b[1]).length - JSON.stringify(a[1]).length);
  for (const [key, list] of lists) {
    let kept = list;
    while (kept.length > 3 && size > LIMIT) {
      kept = kept.slice(0, Math.ceil(kept.length / 2));
      out[key] = kept;
      size = JSON.stringify(out).length;
    }
    if (size <= LIMIT) break;
  }
  return size <= LIMIT ? out : { note: "too much to read at once" };
}

type Shared = Omit<AiInsightProps, "product" | "locale" | "context" | "endpoint"> & { locale: string; context: Record<string, unknown> };

export function PageInsight({ locale, context, ...props }: Shared) {
  if (!copilotUrl()) return null;
  return <AiInsight {...props} product="kadr" locale={lang(locale)} context={fit(context)} />;
}

export function PageExplain({ locale, context, ...props }: Omit<Shared, "task" | "labels" | "variant" | "heading">) {
  if (!copilotUrl()) return null;
  return <AiExplain {...props} product="kadr" locale={lang(locale)} context={fit(context)} />;
}

export function PageSort({
  locale,
  surface,
  options,
  items,
  instruction,
  children,
}: {
  locale: string;
  surface: string;
  options: AiLabelOption[];
  items: AiItem[];
  instruction?: string;
  children: ReactNode;
}) {
  if (!copilotUrl() || items.length === 0) return <>{children}</>;
  return (
    <AiSort product="kadr" surface={surface} locale={lang(locale)} options={options} items={items} {...(instruction ? { instruction } : {})}>
      {children}
    </AiSort>
  );
}
