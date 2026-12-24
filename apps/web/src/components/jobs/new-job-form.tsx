"use client";

import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Field } from "@resana/ui/field";
import { Input, Select, Textarea } from "@resana/ui/input";
import { ProductMark } from "@resana/ui/product-icon";
import { useToast } from "@resana/ui/toast";
import { ClipboardPaste, FilePlus2, FileText, LayoutTemplate, Sparkles } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type FormEvent, useRef, useState } from "react";
import { Link, useRouter } from "@/i18n/navigation";
import { PayNote } from "@/components/pay-note";
import { api, newIdempotencyKey } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import { readToman } from "@/lib/toman";

type Source = "raw" | "template" | "scratch";

export function NewJobForm({ templates }: { templates: { id: string; name: string }[] }) {
  const t = useTranslations("newJob");
  const jobsT = useTranslations("jobs");
  const router = useRouter();
  const toast = useToast();
  const [source, setSource] = useState<Source>("raw");
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  const [uncertain, setUncertain] = useState<{ body: string; key: string } | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const locale = useLocale() as "en" | "fa";
  const other = locale === "en" ? "fa" : "en";
  const [form, setForm] = useState({
    title: "",
    raw_text: "",
    template_id: templates[0]?.id ?? "",
    city: "",
    remote_type: "onsite",
    employment_type: "full_time",
    headcount: "1",
    salary_min: "",
    salary_max: "",
    languages: [locale] as string[],
  });

  function set<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  const money = (v: string) => (readToman(v) ? { amount: readToman(v) * 10, currency: "IRR" } : null);
  const body = {
    title: form.title.trim(),
    raw_text: source === "raw" ? form.raw_text : null,
    template_id: source === "template" ? form.template_id || null : null,
    city: form.city || null,
    remote_type: form.remote_type,
    employment_type: form.employment_type,
    headcount: Number(form.headcount) || 1,
    salary: form.salary_min || form.salary_max ? { min: money(form.salary_min), max: money(form.salary_max), period: "monthly", visible: true } : null,
    languages: form.languages,
  };
  const changed = uncertain !== null && uncertain.body !== JSON.stringify(body);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (inFlight.current || changed) return;
    const next: Record<string, string> = {};
    if (form.title.trim().length < 2) next.title = t("errors.title");
    if (source === "raw" && form.raw_text.trim().length < 20) next.raw_text = t("errors.raw");
    setErrors(next);
    if (Object.keys(next).length) return;
    inFlight.current = true;
    setBusy(true);
    const attempt = uncertain ?? { body: JSON.stringify(body), key: newIdempotencyKey() };
    let job: { id: string };
    try {
      job = await api<{ id: string }>("/v1/jobs", {
        body,
        headers: { "Idempotency-Key": attempt.key },
      });
    } catch (error) {
      inFlight.current = false;
      setBusy(false);
      if (!(error instanceof ApiError) || error.status >= 500 || [408, 409].includes(error.status)) {
        setUncertain(attempt);
      } else {
        toast.push({ tone: "error", title: t("failed"), description: error.message });
      }
      return;
    }
    setUncertain(null);
    router.push(`/jobs/${job.id}/edit?fresh=1`);
  }

  const sources: { id: Source; icon: typeof ClipboardPaste }[] = [
    { id: "raw", icon: ClipboardPaste },
    { id: "template", icon: LayoutTemplate },
    { id: "scratch", icon: FilePlus2 },
  ];

  if (busy && source === "raw") {
    return (
      <div className="surface-card flex flex-col items-center gap-5 px-6 py-20 text-center" role="status" aria-live="polite">
        <ProductMark className="size-12 animate-pulse motion-reduce:animate-none" />
        <h2 className="text-lg font-semibold"><Sparkles aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("writingTitle")}</h2>
        <p className="max-w-md text-muted">{t("writingBody")}</p>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="grid gap-6 lg:grid-cols-[1fr_22rem]" noValidate>
      <div className="surface-card flex flex-col gap-6 p-6">
        <fieldset>
          <legend className="mb-3 text-sm font-bold">{t("sourceLegend")}</legend>
          <div role="radiogroup" className="grid gap-3 sm:grid-cols-3">
            {sources.map(({ id, icon: Icon }) => (
              <button
                key={id}
                type="button"
                role="radio"
                aria-checked={source === id}
                onClick={() => setSource(id)}
                className={cn(
                  "flex flex-col items-start gap-2 rounded-xl border p-4 text-start transition-[border-color,box-shadow]",
                  source === id ? "border-accent/50 bg-accent/5" : "border-line hover:border-ink-400/50",
                )}
              >
                <Icon className={cn("size-5", source === id ? "text-accent" : "text-muted")} strokeWidth={1.75} aria-hidden />
                <span className="font-bold">{t(`sources.${id}.title`)}</span>
                <span className="text-xs text-muted">{t(`sources.${id}.body`)}</span>
              </button>
            ))}
          </div>
        </fieldset>
        <Field label={t("title")} required error={errors.title} hint={t("titleHint")}>
          {(p) => <Input {...p} value={form.title} onChange={(e) => set("title", e.target.value)} placeholder={t("titlePlaceholder")} autoFocus />}
        </Field>
        {source === "raw" ? (
          <Field label={t("raw")} required error={errors.raw_text} hint={t("rawHint")}>
            {(p) => (
              <Textarea
                {...p}
                value={form.raw_text}
                onChange={(e) => set("raw_text", e.target.value)}
                rows={12}
                placeholder={t("rawPlaceholder")}
              />
            )}
          </Field>
        ) : null}
        {source === "template" ? (
          templates.length ? (
            <Field label={t("template")}>
              {(p) => (
                <Select {...p} value={form.template_id} onChange={(e) => set("template_id", e.target.value)}>
                  {templates.map((tpl) => (
                    <option key={tpl.id} value={tpl.id}>
                      {tpl.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          ) : (
            <p className="rounded-xl bg-fg/5 p-4 text-sm text-muted">{t("noTemplates")}</p>
          )
        ) : null}
      </div>
      <aside className="flex flex-col gap-4">
        <div className="surface-card flex flex-col gap-4 p-5">
          <h2 className="font-bold"><FileText aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("basics")}</h2>
          <Field label={t("city")}>
            {(p) => <Input {...p} value={form.city} onChange={(e) => set("city", e.target.value)} placeholder={t("cityPlaceholder")} />}
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("remote")}>
              {(p) => (
                <Select {...p} value={form.remote_type} onChange={(e) => set("remote_type", e.target.value)}>
                  {(["onsite", "hybrid", "remote"] as const).map((v) => (
                    <option key={v} value={v}>
                      {jobsT(`remote.${v}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("employment")}>
              {(p) => (
                <Select {...p} value={form.employment_type} onChange={(e) => set("employment_type", e.target.value)}>
                  {(["full_time", "part_time", "contract", "internship"] as const).map((v) => (
                    <option key={v} value={v}>
                      {jobsT(`employment.${v}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("salaryMin")} hint={t("toman")}>
              {(p) => <Input {...p} inputMode="numeric" dir="ltr" value={form.salary_min} onChange={(e) => set("salary_min", e.target.value)} />}
            </Field>
            <Field label={t("salaryMax")} hint={t("toman")}>
              {(p) => <Input {...p} inputMode="numeric" dir="ltr" value={form.salary_max} onChange={(e) => set("salary_max", e.target.value)} />}
            </Field>
          </div>
          <PayNote low={form.salary_min} high={form.salary_max} />
          <Field label={t("headcount")}>
            {(p) => <Input {...p} type="number" min={1} max={500} value={form.headcount} onChange={(e) => set("headcount", e.target.value)} />}
          </Field>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-sky-700"
              checked={form.languages.length > 1}
              onChange={(e) => set("languages", e.target.checked ? [locale, other] : [locale])}
            />
            {t("otherLanguage")}
          </label>
        </div>
        {uncertain && !busy ? (
          <div role="alert" className="grid gap-3 rounded-lg border border-line p-4 text-sm">
            <p>{t(changed ? "changedAfterFailure" : "unconfirmed")}</p>
            <Link href="/jobs?status=draft" target="_blank" rel="noreferrer" className="w-fit font-semibold underline underline-offset-4">
              {t("reviewDrafts")}
            </Link>
            {changed ? (
              <Button type="button" onClick={() => setUncertain(null)}>{t("acknowledgeChanges")}</Button>
            ) : null}
          </div>
        ) : null}
        <Button type="submit" variant="primary" size="lg" disabled={changed} loading={busy} icon={<Sparkles className="size-4" aria-hidden />}>
          {uncertain && !changed ? t("sameAttempt") : source === "raw" ? t("submitAi") : t("submit")}
        </Button>
        <p className="text-center text-xs text-muted">{t("draftNote")}</p>
      </aside>
    </form>
  );
}
