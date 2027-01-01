"use client";

import { useToast } from "@resana/ui/toast";
import { Plus, Tag, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function TagEditor({
  applicationId,
  tags,
  version,
  editable,
  onChanged,
}: {
  applicationId: string;
  tags: string[];
  version: number;
  editable: boolean;
  onChanged: () => Promise<void> | void;
}) {
  const t = useTranslations("tags");
  const common = useTranslations("common");
  const toast = useToast();
  const [draft, setDraft] = useState("");
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState(false);
  const keyboardExit = useRef(false);

  async function save(next: string[]) {
    setBusy(true);
    try {
      await api(`/v1/applications/${applicationId}`, { method: "PATCH", body: { tags: next }, headers: { "If-Match": `"${version}"` } });
      await onChanged();
    } catch (error) {
      const stale = error instanceof ApiError && error.status === 412;
      toast.push({ tone: "error", title: stale ? t("stale") : common("errorTitle"), description: error instanceof ApiError && !stale ? error.message : undefined });
      if (stale) await onChanged();
    } finally {
      setBusy(false);
    }
  }

  async function add() {
    const value = draft.trim().toLowerCase().replace(/\s+/g, "-").slice(0, 40);
    setDraft("");
    setAdding(false);
    if (!value || tags.includes(value)) return;
    await save([...tags, value]);
  }

  if (!tags.length && !editable) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5" aria-busy={busy}>
      <Tag className="size-3.5 text-muted" strokeWidth={1.75} aria-hidden />
      <span className="sr-only">{t("label")}</span>
      {tags.map((tag) => (
        <span key={tag} className="inline-flex h-7 items-center gap-1 rounded-full bg-accent/10 ps-2.5 pe-1 text-xs font-semibold text-accent">
          {tag}
          {editable ? (
            <button
              type="button"
              onClick={() => save(tags.filter((x) => x !== tag))}
              disabled={busy}
              className="grid size-5 place-items-center rounded-full hover:bg-accent/15 disabled:opacity-50"
              aria-label={t("remove", { tag })}
            >
              <X className="size-3" aria-hidden />
            </button>
          ) : null}
        </span>
      ))}
      {editable && adding ? (
        <input
          autoFocus
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onBlur={() => {
            if (!keyboardExit.current) void add();
          }}
          onKeyDown={(e) => {
            if (e.key !== "Escape" && e.key !== "Enter") return;
            e.preventDefault();
            e.stopPropagation();
            keyboardExit.current = true;
            if (e.key === "Escape") {
              setDraft("");
              setAdding(false);
            } else void add();
          }}
          aria-label={t("new")}
          placeholder={t("placeholder")}
          className="h-7 w-32 rounded-full border border-line bg-surface px-3 text-xs outline-none focus:border-accent"
        />
      ) : null}
      {editable && !adding ? (
        <button
          type="button"
          ref={(button) => {
            if (button && keyboardExit.current) {
              keyboardExit.current = false;
              button.focus({ preventScroll: true });
            }
          }}
          onClick={() => setAdding(true)}
          className="inline-flex h-7 items-center gap-1 rounded-full border border-dashed border-line px-2.5 text-xs text-muted hover:border-accent hover:text-fg"
        >
          <Plus className="size-3" aria-hidden />
          {t("add")}
        </button>
      ) : null}
    </div>
  );
}
