"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Input, Select, Switch } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import {
  ArrowDown,
  ArrowUp,
  Eye,
  FileUp,
  Hash,
  ListChecks,
  Lock,
  Plus,
  ShieldCheck,
  ToggleLeft,
  Trash2,
  Type,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

const FIELD_KEYS = ["name", "phone", "email", "resume", "cover_letter", "city", "linkedin", "portfolio"] as const;
const ALWAYS = new Set(["name", "phone"]);
const TYPES = ["text", "choice", "yes_no", "number", "file"] as const;
const TYPE_ICON = { text: Type, choice: ListChecks, yes_no: ToggleLeft, number: Hash, file: FileUp } as const;

type FieldKey = (typeof FIELD_KEYS)[number];
type QuestionType = (typeof TYPES)[number];

export interface FormQuestion {
  id?: string | null;
  type: QuestionType;
  label_fa: string;
  label_en?: string | null;
  options: string[];
  required: boolean;
  knockout_ref?: string | null;
}

export interface ApplicationForm {
  fields: { key: FieldKey; required: boolean }[];
  questions: FormQuestion[];
  self_id_enabled: boolean;
  version: number | null;
}

export function FormEditor({ jobId, initial, editable }: { jobId: string; initial: ApplicationForm; editable: boolean }) {
  const t = useTranslations("formEditor");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const router = useRouter();
  const [form, setForm] = useState(initial);
  const [saved, setSaved] = useState(initial);
  const [busy, setBusy] = useState(false);
  const dirty = useMemo(() => JSON.stringify(form) !== JSON.stringify(saved), [form, saved]);
  const collected = new Map(form.fields.map((f) => [f.key, f]));
  const custom = form.questions.filter((q) => !q.knockout_ref);
  const knockouts = form.questions.filter((q) => q.knockout_ref);

  function setField(key: FieldKey, on: boolean, required?: boolean) {
    setForm((current) => {
      const rest = current.fields.filter((f) => f.key !== key);
      if (!on) return { ...current, fields: rest };
      const previous = current.fields.find((f) => f.key === key);
      const next = { key, required: required ?? previous?.required ?? false };
      const ordered = FIELD_KEYS.flatMap((k) => (k === key ? [next] : rest.filter((f) => f.key === k)));
      return { ...current, fields: ordered };
    });
  }

  function setQuestions(next: FormQuestion[]) {
    setForm((current) => ({ ...current, questions: [...next, ...current.questions.filter((q) => q.knockout_ref)] }));
  }

  function updateQuestion(index: number, patch: Partial<FormQuestion>) {
    setQuestions(custom.map((q, i) => (i === index ? { ...q, ...patch } : q)));
  }

  function moveQuestion(index: number, delta: number) {
    const next = [...custom];
    const [item] = next.splice(index, 1);
    if (!item) return;
    next.splice(index + delta, 0, item);
    setQuestions(next);
  }

  const problems = custom.flatMap((q, i) => {
    const issues: string[] = [];
    if (!q.label_fa.trim() && !(q.label_en ?? "").trim()) issues.push(t("problems.label", { n: i + 1 }));
    if (q.type === "choice" && q.options.filter((o) => o.trim()).length < 2) issues.push(t("problems.options", { n: i + 1 }));
    return issues;
  });

  async function save() {
    setBusy(true);
    try {
      const body = {
        fields: form.fields,
        self_id_enabled: form.self_id_enabled,
        questions: form.questions.map((q) => ({
          ...q,
          label_fa: q.label_fa.trim() || (q.label_en ?? "").trim(),
          label_en: (q.label_en ?? "").trim() || null,
          options: q.type === "choice" ? q.options.map((o) => o.trim()).filter(Boolean) : [],
        })),
      };
      const res = await api<ApplicationForm>(`/v1/jobs/${jobId}/application-form`, {
        method: "PUT",
        body,
        headers: form.version ? { "If-Match": `"${form.version}"` } : {},
      });
      setForm(res);
      setSaved(res);
      toast.push({ tone: "success", title: t("saved") });
      router.refresh();
    } catch (error) {
      const stale = error instanceof ApiError && error.status === 412;
      toast.push({ tone: "error", title: stale ? t("stale") : common("errorTitle"), description: error instanceof ApiError && !stale ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  const label = (q: FormQuestion) => (locale === "en" ? q.label_en || q.label_fa : q.label_fa || q.label_en) || t("untitled");

  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1.25fr_1fr]">
      <div className="flex flex-col gap-6">
        <Card>
          <CardHeader title={t("fields")} description={t("fieldsHint")} icon={<ListChecks className="size-5" strokeWidth={1.75} aria-hidden />} />
          <ul className="divide-y divide-line">
            {FIELD_KEYS.map((key) => {
              const field = collected.get(key);
              const locked = ALWAYS.has(key);
              return (
                <li key={key} className="flex flex-wrap items-center gap-3 px-5 py-3">
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2 text-sm font-semibold">
                      {t(`fieldNames.${key}`)}
                      {locked ? <Lock className="size-3.5 text-muted" aria-label={t("alwaysCollected")} /> : null}
                    </span>
                    <span className="block text-xs text-muted">{t(`fieldHints.${key}`)}</span>
                  </span>
                  <label className={cn("flex items-center gap-2 text-xs", !field && "opacity-40")}>
                    <input
                      type="checkbox"
                      className="accent-sky-700"
                      checked={locked || Boolean(field?.required)}
                      disabled={!editable || locked || !field}
                      onChange={(e) => setField(key, true, e.target.checked)}
                    />
                    {t("required")}
                  </label>
                  <Switch checked={locked || Boolean(field)} disabled={!editable || locked} onChange={(on) => setField(key, on)} label={t("collect", { field: t(`fieldNames.${key}`) })} />
                </li>
              );
            })}
          </ul>
        </Card>

        <Card>
          <CardHeader
            title={t("questions")}
            description={t("questionsHint")}
            icon={<Type className="size-5" strokeWidth={1.75} aria-hidden />}
            action={<Badge tone="neutral">{t("count", { count: custom.length, max: 20 - knockouts.length })}</Badge>}
          />
          <CardBody className="flex flex-col gap-4">
            {custom.length === 0 ? <p className="rounded-xl bg-surface-2 p-4 text-sm text-muted">{t("noQuestions")}</p> : null}
            {custom.map((q, i) => {
              const Icon = TYPE_ICON[q.type];
              return (
                <fieldset key={q.id ?? `new-${i}`} className="flex flex-col gap-3 rounded-xl border border-line p-4" disabled={!editable}>
                  <legend className="sr-only">{t("questionN", { n: i + 1 })}</legend>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="grid size-8 place-items-center rounded-xl bg-accent/10 text-accent" aria-hidden>
                      <Icon className="size-4" strokeWidth={1.75} />
                    </span>
                    <Select aria-label={t("type")} value={q.type} onChange={(e) => updateQuestion(i, { type: e.target.value as QuestionType })} className="h-9 w-auto">
                      {TYPES.map((type) => (
                        <option key={type} value={type}>
                          {t(`types.${type}`)}
                        </option>
                      ))}
                    </Select>
                    <label className="flex items-center gap-2 text-xs">
                      <input type="checkbox" className="accent-sky-700" checked={q.required} onChange={(e) => updateQuestion(i, { required: e.target.checked })} />
                      {t("required")}
                    </label>
                    <span className="ms-auto flex gap-1">
                      <Button size="sm" variant="ghost" aria-label={t("moveUp")} disabled={i === 0} onClick={() => moveQuestion(i, -1)} icon={<ArrowUp className="size-4" aria-hidden />} />
                      <Button size="sm" variant="ghost" aria-label={t("moveDown")} disabled={i === custom.length - 1} onClick={() => moveQuestion(i, 1)} icon={<ArrowDown className="size-4" aria-hidden />} />
                      <Button size="sm" variant="ghost" aria-label={t("remove")} className="text-danger-700 dark:text-red-copper" onClick={() => setQuestions(custom.filter((_, j) => j !== i))} icon={<Trash2 className="size-4" aria-hidden />} />
                    </span>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <Input aria-label={t("labelEn")} placeholder={t("labelEn")} value={q.label_en ?? ""} onChange={(e) => updateQuestion(i, { label_en: e.target.value })} dir="ltr" />
                    <Input aria-label={t("labelFa")} placeholder={t("labelFa")} value={q.label_fa} onChange={(e) => updateQuestion(i, { label_fa: e.target.value })} dir="rtl" />
                  </div>
                  {q.type === "choice" ? (
                    <div className="flex flex-col gap-2">
                      <p className="text-xs font-medium text-muted">{t("options")}</p>
                      {q.options.map((option, k) => (
                        <div key={k} className="flex items-center gap-2">
                          <Input
                            aria-label={t("optionN", { n: k + 1 })}
                            value={option}
                            onChange={(e) => updateQuestion(i, { options: q.options.map((o, j) => (j === k ? e.target.value : o)) })}
                          />
                          <Button size="sm" variant="ghost" aria-label={t("removeOption")} onClick={() => updateQuestion(i, { options: q.options.filter((_, j) => j !== k) })} icon={<Trash2 className="size-4" aria-hidden />} />
                        </div>
                      ))}
                      <Button size="sm" variant="soft" className="self-start" onClick={() => updateQuestion(i, { options: [...q.options, ""] })} icon={<Plus className="size-4" aria-hidden />}>
                        {t("addOption")}
                      </Button>
                    </div>
                  ) : null}
                </fieldset>
              );
            })}
            {editable ? (
              <div className="flex flex-wrap gap-2">
                {TYPES.map((type) => {
                  const Icon = TYPE_ICON[type];
                  return (
                    <Button
                      key={type}
                      size="sm"
                      variant="outline"
                      disabled={form.questions.length >= 20}
                      onClick={() => setQuestions([...custom, { type, label_fa: "", label_en: "", options: type === "choice" ? ["", ""] : [], required: false }])}
                      icon={<Icon className="size-4" strokeWidth={1.75} aria-hidden />}
                    >
                      {t(`types.${type}`)}
                    </Button>
                  );
                })}
              </div>
            ) : null}
            {knockouts.length ? (
              <div className="rounded-xl border border-copper/30 bg-copper/5 p-4 text-sm">
                <p className="font-semibold text-copper-700 dark:text-copper">{t("knockouts", { count: knockouts.length })}</p>
                <p className="mt-1 text-xs text-muted">{t("knockoutsHint")}</p>
              </div>
            ) : null}
          </CardBody>
        </Card>

        <Card>
          <CardBody className="flex items-start justify-between gap-4">
            <span>
              <span className="flex items-center gap-2 font-semibold">
                <ShieldCheck className="size-4 text-accent" strokeWidth={1.75} aria-hidden />
                {t("selfId")}
              </span>
              <span className="mt-1 block text-sm text-muted">{t("selfIdHint")}</span>
            </span>
            <Switch checked={form.self_id_enabled} disabled={!editable} onChange={(on) => setForm((c) => ({ ...c, self_id_enabled: on }))} label={t("selfId")} />
          </CardBody>
        </Card>

        {editable && (dirty || busy) ? (
          <div className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface/95 px-4 py-3 shadow-lg backdrop-blur">
            <p className={cn("text-sm", problems.length ? "text-danger-700 dark:text-red-copper" : "text-muted")}>{problems[0] ?? (dirty ? t("unsaved") : t("upToDate"))}</p>
            <div className="flex gap-2">
              <Button variant="ghost" disabled={!dirty || busy} onClick={() => setForm(saved)}><X aria-hidden />
                {t("discard")}
              </Button>
              <Button variant="primary" loading={busy} disabled={!dirty || problems.length > 0} onClick={save}>
                {common("save")}
              </Button>
            </div>
          </div>
        ) : null}
      </div>

      <aside className="xl:sticky xl:top-6 xl:self-start" aria-labelledby="form-preview-title">
        <Card className="overflow-hidden">
          <div className="flex items-center gap-2 border-b border-line bg-surface-2 px-5 py-3">
            <Eye className="size-4 text-muted" aria-hidden />
            <h2 id="form-preview-title" className="text-sm font-bold"><Eye aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
              {t("preview")}
            </h2>
          </div>
          <CardBody className="flex flex-col gap-4">
            {form.fields.map((f) => (
              <div key={f.key} className="flex flex-col gap-1.5">
                <span className="text-sm font-medium">
                  {t(`fieldNames.${f.key}`)}
                  {f.required || ALWAYS.has(f.key) ? <span className="text-danger-700 dark:text-red-copper"> *</span> : null}
                </span>
                {f.key === "resume" ? (
                  <span className="flex h-20 items-center justify-center rounded-xl border border-dashed border-line text-xs text-muted">{t("dropResume")}</span>
                ) : f.key === "cover_letter" ? (
                  <span className="h-20 rounded-xl border border-line bg-surface" />
                ) : (
                  <span className="h-10 rounded-xl border border-line bg-surface" />
                )}
              </div>
            ))}
            {form.questions.map((q, i) => (
              <div key={q.id ?? `p-${i}`} className="flex flex-col gap-1.5">
                <span className="text-sm font-medium">
                  {label(q)}
                  {q.required ? <span className="text-danger-700 dark:text-red-copper"> *</span> : null}
                </span>
                {q.type === "yes_no" ? (
                  <span className="flex gap-2">
                    <span className="rounded-xl border border-line px-4 py-2 text-xs">{common("yes")}</span>
                    <span className="rounded-xl border border-line px-4 py-2 text-xs">{common("no")}</span>
                  </span>
                ) : q.type === "choice" ? (
                  <span className="flex flex-wrap gap-2">
                    {q.options.filter(Boolean).map((o) => (
                      <span key={o} className="rounded-full border border-line px-3 py-1 text-xs">
                        {o}
                      </span>
                    ))}
                  </span>
                ) : q.type === "file" ? (
                  <span className="flex h-12 items-center justify-center rounded-xl border border-dashed border-line text-xs text-muted">{t("attach")}</span>
                ) : (
                  <span className="h-10 rounded-xl border border-line bg-surface" />
                )}
              </div>
            ))}
            {form.self_id_enabled ? <p className="rounded-xl bg-accent/5 p-3 text-xs text-muted">{t("selfIdPreview")}</p> : null}
          </CardBody>
        </Card>
      </aside>
    </div>
  );
}
