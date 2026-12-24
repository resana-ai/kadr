"use client";

import { Download, RefreshCw } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";

export interface ImportIssue {
  row?: number;
  file?: string;
  code?: string;
}

interface Report {
  id: string;
  issue_count?: number;
  errors: ImportIssue[];
}

function safeName(file?: string) {
  if (!file || /[?#]/.test(file)) return "";
  return (file.split(/[\\/]/).pop() ?? "").replace(/[\p{Cf}\p{Cc}\p{Cs}]/gu, "").trim().slice(0, 255);
}

function cell(text: string) {
  const escaped = text.replaceAll('"', '""');
  return '"' + (/^[\s\p{Cf}]*[=+@-]/u.test(escaped) ? "'" : "") + escaped + '"';
}

export function issueCsv(headers: string[], issues: ImportIssue[], advice: (item: ImportIssue) => string) {
  const rows = issues.map((item) => [item.row ? String(item.row) : "", safeName(item.file), advice(item)]);
  return "\uFEFF" + [headers, ...rows].map((row) => row.map(cell).join(",")).join("\r\n") + "\r\n";
}

const action = "inline-flex min-h-11 items-center gap-2 rounded-control border border-line px-3 py-2 text-sm font-medium hover:bg-surface-2 disabled:opacity-60";

export function ImportRefresh() {
  const t = useTranslations("imports");
  const router = useRouter();
  const [pending, transition] = useTransition();
  return (
    <button type="button" className={action} disabled={pending} onClick={() => transition(() => router.refresh())}>
      <RefreshCw className="size-4" aria-hidden />
      {t("refresh")}
    </button>
  );
}

export function ImportIssues({ id, count, initial }: { id: string; count: number; initial: ImportIssue[] }) {
  const t = useTranslations("imports");
  const [items, setItems] = useState(initial);
  const [visible, setVisible] = useState(20);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  function advice(item: ImportIssue) {
    const code = item.code;
    if (!code || !/^[a-z_]+$/.test(code) || !t.has("recovery." + code)) return t("recovery.other");
    return t("recovery." + code);
  }

  async function read(download: boolean) {
    if (busy) return;
    setFailed(false);
    if (!download && items.length === count) {
      setVisible((size) => size + 20);
      return;
    }
    setBusy(true);
    try {
      const report = await api<Report>("/v1/imports/" + encodeURIComponent(id));
      if (report.id !== id || report.errors.length !== count || (report.issue_count ?? count) !== count) {
        setFailed(true);
        return;
      }
      if (!download) {
        setItems(report.errors);
        setVisible((size) => size + 20);
        return;
      }
      const csv = issueCsv([t("rowNumber"), t("file"), t("action")], report.errors, advice);
      const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
      try {
        const link = document.createElement("a");
        link.href = url;
        link.download = "kadr-import-" + id + ".csv";
        link.click();
      } finally {
        window.setTimeout(URL.revokeObjectURL.bind(URL, url), 1000);
      }
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="mt-2">
      <summary className="min-h-11 cursor-pointer py-3 text-sm font-medium">{t("errors")} ({count})</summary>
      <ul className="divide-y divide-line text-sm">
        {items.slice(0, visible).map((item, index) => (
          <li key={index} className="py-2">
            {item.row ? <span className="font-medium">{t("row", { row: item.row })} </span> : null}
            {safeName(item.file) ? <bdi dir="auto" className="break-all">{safeName(item.file)}</bdi> : null}
            <p className="text-muted">{advice(item)}</p>
          </li>
        ))}
      </ul>
      <p role="status" className="py-2 text-xs text-muted">{t("showing", { count: Math.min(visible, items.length), total: count })}</p>
      <div className="flex flex-wrap gap-2">
        {visible < count ? (
          <button type="button" className={action} disabled={busy} onClick={() => void read(false)}>{t("more")}</button>
        ) : null}
        <button type="button" className={action} disabled={busy} onClick={() => void read(true)}>
          <Download className="size-4" aria-hidden />
          {t("report")}
        </button>
      </div>
      {failed ? <p role="alert" className="mt-2 text-sm">{t("reportFailed")}</p> : null}
    </details>
  );
}
