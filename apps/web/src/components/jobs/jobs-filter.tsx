"use client";

import { cn } from "@resana/ui/cn";
import { Input } from "@resana/ui/input";
import { Search } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, useTransition } from "react";
import { JobPins } from "./job-pins";
import { usePathname, useRouter } from "@/i18n/navigation";

const STATUSES = ["active", "draft", "pending_approval", "closed", "all"] as const;

export function JobsFilter() {
  const t = useTranslations("jobs.filter");
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const [pending, start] = useTransition();
  const status = STATUSES.find(value => value === params.get("status")) ?? "active";
  const [q, setQ] = useState(params.get("q") ?? "");

  function push(next: Record<string, string | null>) {
    const search = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(next)) {
      if (v) search.set(k, v);
      else search.delete(k);
    }
    search.delete("cursor");
    start(() => router.replace(`${pathname}?${search.toString()}`));
  }

  const searchTimer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(searchTimer.current), []);

  function editQuery(value: string) {
    window.clearTimeout(searchTimer.current);
    setQ(value);
    searchTimer.current = window.setTimeout(() => {
      if ((params.get("q") ?? "") !== value) push({ q: value || null });
    }, 300);
  }

  return (
    <>
    <div className={cn("mb-3 flex flex-col gap-3 sm:flex-row sm:items-center", pending && "opacity-70")}>
      <div
        role="radiogroup"
        aria-label={t("status")}
        className="grid min-w-0 grid-cols-6 gap-1 rounded-control border border-line bg-surface p-1 sm:inline-flex sm:flex-wrap"
      >
        {STATUSES.map((s, index) => (
          <label
            key={s}
            className={cn("flex min-w-0 flex-auto", index < 3 ? "col-span-2" : "col-span-3")}
          >
            <input
              className="peer sr-only"
              type="radio"
              name="job-status"
              value={s}
              checked={status === s}
              onChange={() => {
                window.clearTimeout(searchTimer.current);
                push({ status: s === "active" ? null : s, q: q || null });
              }}
            />
            <span className="flex min-h-11 flex-1 cursor-pointer items-center justify-center rounded-lg px-2 py-1 text-center text-sm font-medium leading-tight text-muted transition-colors hover:text-fg peer-checked:bg-ink-950 peer-checked:text-white peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-fg sm:min-h-9 sm:px-3 dark:peer-checked:bg-ink-100 dark:peer-checked:text-ink-950">
              {t(s)}
            </span>
          </label>
        ))}
      </div>
      <label className="relative sm:ms-auto sm:w-72">
        <span className="sr-only">{t("search")}</span>
        <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted" strokeWidth={1.75} aria-hidden />
        <Input value={q} onChange={(e) => editQuery(e.target.value)} placeholder={t("search")} className="ps-9" />
      </label>
    </div>
    <JobPins
      filters={{ q, status }}
      apply={(filters) => {
        window.clearTimeout(searchTimer.current);
        setQ(filters.q ?? "");
        const current = new URLSearchParams({ status: filters.status });
        if (filters.q) current.set("q", filters.q);
        start(() => router.replace(`${pathname}?${current.toString()}`));
      }}
    />
    </>
  );
}
