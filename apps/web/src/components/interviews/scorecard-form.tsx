"use client";

import { Button } from "@resana/ui/button";
import { Textarea } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { cn } from "@resana/ui/cn";
import { Plus, Send } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { KitAttribute } from "@/lib/types";

const RECOMMENDATIONS = ["strong_no", "no", "yes", "strong_yes"] as const;
const RATINGS = [1, 2, 3, 4] as const;

interface Row {
  name: string;
  guidance?: string | null;
  rating: number | null;
  evidence: string;
}

export function ScorecardForm({ interviewId, attributes }: { interviewId: string; attributes: KitAttribute[] }) {
  const t = useTranslations("interviews.scorecard");
  const toast = useToast();
  const router = useRouter();
  const [rows, setRows] = useState<Row[]>(() =>
    (attributes.length ? attributes : [{ name: "" }]).map((a) => ({ name: a.name, guidance: a.guidance, rating: null, evidence: "" })),
  );
  const [recommendation, setRecommendation] = useState<(typeof RECOMMENDATIONS)[number] | null>(null);
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ready = recommendation !== null && rows.every((r) => r.name.trim() && r.rating !== null && ((r.rating !== 1 && r.rating !== 4) || r.evidence.trim()));

  function update(index: number, patch: Partial<Row>) {
    setRows((current) => current.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/v1/interviews/${interviewId}/scorecards`, {
        method: "POST",
        body: {
          attributes: rows.map((r) => ({ name: r.name.trim(), rating: r.rating, evidence: r.evidence.trim() })),
          recommendation,
          notes: notes.trim() || null,
        },
      });
      toast.push({ tone: "success", title: t("submitted") });
      router.refresh();
    } catch (err) {
      const message = err instanceof ApiError ? err.message : t("failed");
      setError(message);
      toast.push({ tone: "error", title: t("failed"), description: message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-6" noValidate>
      <fieldset className="flex flex-col gap-4">
        <legend className="mb-1 text-base font-bold">{t("attributes")}</legend>
        {rows.map((row, index) => (
          <div key={index} className="rounded-xl border border-line bg-surface p-4">
            {attributes.length ? (
              <p className="font-bold">{row.name}</p>
            ) : (
              <label className="flex flex-col gap-1.5 text-sm font-medium">
                {t("custom")}
                <input
                  value={row.name}
                  onChange={(e) => update(index, { name: e.target.value })}
                  className="h-10 rounded-control border border-line bg-surface px-3 outline-none focus:border-accent focus:ring-4 focus:ring-accent/15"
                  required
                />
              </label>
            )}
            {row.guidance ? <p className="mt-1 text-sm text-muted">{row.guidance}</p> : null}
            <div role="radiogroup" aria-label={t("rating", { name: row.name || t("custom") })} className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
              {RATINGS.map((value) => (
                <label
                  key={value}
                  className={cn(
                    "flex cursor-pointer items-center justify-center gap-2 rounded-xl border px-3 py-2 text-sm font-medium transition-colors",
                    row.rating === value ? "border-accent bg-accent/10 text-accent" : "border-line hover:bg-fg/[0.03]",
                  )}
                >
                  <input type="radio" name={`rating-${index}`} value={value} checked={row.rating === value} onChange={() => update(index, { rating: value })} className="sr-only" />
                  <span className="font-latin tabular-nums">{value}</span>
                  {t(`ratings.${value}`)}
                </label>
              ))}
            </div>
            <label className="mt-3 flex flex-col gap-1.5 text-sm font-medium">
              {t("evidence")}
              <Textarea value={row.evidence} onChange={(e) => update(index, { evidence: e.target.value })} rows={2} maxLength={2000} required={row.rating === 1 || row.rating === 4} />
              <span className="text-xs font-normal text-muted">{t("evidenceHint")}</span>
            </label>
          </div>
        ))}
        {attributes.length === 0 ? (
          <Button type="button" variant="ghost" className="self-start" onClick={() => setRows((r) => [...r, { name: "", rating: null, evidence: "" }])} icon={<Plus className="size-4" aria-hidden />}>
            {t("addAttribute")}
          </Button>
        ) : null}
      </fieldset>

      <fieldset>
        <legend className="mb-3 text-base font-bold">{t("recommendation")}</legend>
        <div role="radiogroup" className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {RECOMMENDATIONS.map((value) => (
            <label
              key={value}
              className={cn(
                "flex cursor-pointer items-center justify-center rounded-xl border px-3 py-3 text-sm font-bold transition-colors",
                recommendation === value
                  ? value.endsWith("no")
                    ? "border-red-copper bg-red-copper/10 text-danger-700 dark:text-red-copper"
                    : "border-success bg-success/10 text-success-700 dark:text-success"
                  : "border-line hover:bg-fg/[0.03]",
              )}
            >
              <input type="radio" name="recommendation" value={value} checked={recommendation === value} onChange={() => setRecommendation(value)} className="sr-only" />
              {t(`recommendations.${value}`)}
            </label>
          ))}
        </div>
      </fieldset>

      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {t("notes")}
        <Textarea value={notes} onChange={(e) => setNotes(e.target.value)} rows={4} maxLength={5000} />
      </label>

      {error ? (
        <p role="alert" className="rounded-xl bg-red-copper/10 px-4 py-3 text-sm text-danger-700 dark:text-red-copper">
          {error}
        </p>
      ) : null}
      <Button type="submit" variant="primary" size="lg" loading={busy} disabled={!ready} className="self-start" icon={<Send className="size-4" aria-hidden />}>
        {t("submit")}
      </Button>
    </form>
  );
}
