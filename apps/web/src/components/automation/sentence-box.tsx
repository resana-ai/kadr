"use client";

import { Button } from "@resana/ui/button";
import { Textarea } from "@resana/ui/input";
import { Sparkles } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

interface Written {
  available: boolean;
  problems?: string[];
  left_out?: string[];
}

export function SentenceBox<T extends Written>({
  path,
  jobId,
  label,
  placeholder,
  examples,
  onWritten,
}: {
  path: string;
  jobId?: string | null;
  label: string;
  placeholder: string;
  examples: string[];
  onWritten: (result: T, sentence: string) => void;
}) {
  const t = useTranslations("sentenceBox");
  const id = useId();
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [notes, setNotes] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function write() {
    setBusy(true);
    setError(null);
    setNotes([]);
    try {
      const result = await api<T>(path, { body: { sentence: text.trim(), job_id: jobId ?? null } });
      if (!result.available) {
        setError(t("off"));
        return;
      }
      setNotes([...(result.problems ?? []), ...(result.left_out ?? [])]);
      onWritten(result, text.trim());
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : t("failed"));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="rounded-card border border-line bg-surface-2 p-4">
      <label htmlFor={id} className="flex items-center gap-2 text-sm font-semibold">
        <Sparkles className="size-4 text-accent" strokeWidth={1.75} aria-hidden />
        {label}
      </label>
      <Textarea id={id} rows={2} value={text} maxLength={1000} placeholder={placeholder} onChange={(e) => setText(e.target.value)} className="mt-3 min-h-16" />
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" variant="ai" loading={busy} disabled={text.trim().length < 6} onClick={write}>
          {busy ? t("writing") : t("write")}
        </Button>
        {text
          ? null
          : examples.map((example) => (
              <button key={example} type="button" onClick={() => setText(example)} className="rounded-full border border-line px-3 py-1 text-start text-xs text-muted hover:text-fg">
                {example}
              </button>
            ))}
      </div>
      <div aria-live="polite">
        {error ? <p className="mt-3 text-sm text-danger-700 dark:text-red-copper">{error}</p> : null}
        {notes.length ? (
          <div className="mt-3 text-sm">
            <p className="font-medium">{t("leftOut")}</p>
            <ul className="mt-1 list-inside list-disc text-muted">
              {notes.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>
    </div>
  );
}
