"use client";

import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type Found, type Hits, RecordPicker } from "@/components/record-picker";
import { api } from "@/lib/api/browser";
import type { JobListItem, Page } from "@/lib/types";

type Titled = Pick<JobListItem, "id" | "title"> & { title_en?: string | null };

function named(job: Titled, locale: string): string {
  return locale === "fa" ? job.title : job.title_en || job.title;
}

export function JobPicker({
  status = "active",
  without,
  selected,
  onPick,
  ...rest
}: {
  status?: string;
  without?: string;
  selected?: Found | null;
  onPick?: (job: Found | null) => void;
  label: string;
  placeholder: string;
  id?: string;
  name?: string;
  required?: boolean;
  clearable?: boolean;
  keep?: boolean;
  className?: string;
  "aria-describedby"?: string;
  "aria-invalid"?: boolean;
}) {
  const t = useTranslations("status.job");
  const locale = useLocale();
  async function search(words: string, cursor?: string): Promise<Hits> {
    const query = new URLSearchParams({ status, limit: "20", ...(words ? { q: words } : {}) });
    if (cursor) query.set("cursor", cursor);
    const page = await api<Page<JobListItem & Titled>>(`/v1/jobs?${query}`);
    const shown = page.items.filter((job) => job.id !== without);
    const removed = page.items.length - shown.length;
    const total = !without
      ? (page.total ?? null)
      : removed && page.total != null
        ? Math.max(shown.length, page.total - removed)
        : !cursor && !page.next_cursor && !page.has_more
          ? shown.length
          : null;
    return {
      items: shown.map((job) => ({ id: job.id, label: named(job, locale), note: `${t.has(job.status) ? t(job.status) : job.status} · ${job.id.slice(-6)}` })),
      total,
      next: page.next_cursor ?? null,
    };
  }
  return <RecordPicker selected={selected} onPick={onPick} search={search} {...rest} />;
}

export function JobChip({ id, onRemove }: { id: string; onRemove: () => void }) {
  const locale = useLocale();
  const job = useQuery({ queryKey: ["job-title", id], queryFn: () => api<Titled>(`/v1/jobs/${id}`), staleTime: 300_000 });
  const title = job.data ? named(job.data, locale) : id;
  return (
    <span className="inline-flex max-w-full items-center gap-1 rounded-full border border-line bg-surface-2 py-1 pe-1 ps-3 text-xs">
      <span className="truncate">{title}</span>
      <button type="button" aria-label={locale === "fa" ? `حذف ${title}` : `Remove ${title}`} onClick={onRemove} className="rounded-full p-1 text-muted hover:text-fg">
        <X className="size-3.5" aria-hidden />
      </button>
    </span>
  );
}
