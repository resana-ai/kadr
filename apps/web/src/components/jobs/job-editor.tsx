"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Select, Switch, Textarea } from "@resana/ui/input";
import { relativeTime } from "@resana/ui/jalali";
import { SectionTitle } from "@resana/ui/section-title";
import { useToast } from "@resana/ui/toast";
import {
  ArrowLeft,
  Check,
  CheckCircle2,
  CircleAlert,
  FileText,
  ListChecks,
  Pencil,
  Plus,
  ShieldAlert,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { Refine } from "@/components/refine";
import { useMe } from "@/components/me-context";
import { PayNote } from "@/components/pay-note";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import { readToman } from "@/lib/toman";
import type { AiDraft, InclusiveFlag, Job } from "@/lib/types";

interface CriterionRow {
  key: string;
  id?: string | null;
  text: string;
  kind: "must" | "nice";
  weight: number;
  skill_ref?: string | null;
  suggested?: boolean;
}

interface KnockoutRow {
  key: string;
  id?: string | null;
  question: string;
  answer_type: "yes_no" | "number" | "choice";
  expected: unknown;
  justification: string;
}

let seq = 0;
const key = () => `row${(seq += 1)}`;

function rowsFrom(job: Job) {
  return {
    criteria: job.criteria.map<CriterionRow>((c) => ({
      key: key(),
      id: c.id,
      text: c.text,
      kind: c.kind,
      weight: c.weight,
      skill_ref: c.skill_ref,
      suggested: c.suggested,
    })),
    knockouts: job.knockouts.map<KnockoutRow>((k) => ({
      key: key(),
      id: k.id,
      question: k.question,
      answer_type: k.answer_type,
      expected: k.expected,
      justification: k.justification,
    })),
  };
}

function isDraftResult(before: Job, next: Job) {
  return before.id === next.id && before.status === "draft" && next.status === "draft" &&
    next.version === before.version + 1 && before.draft?.state === "preparing" &&
    before.draft.asked_at === next.draft?.asked_at &&
    (next.draft?.state === "ready" || next.draft?.state === "failed");
}

export function JobEditor({ initial, etag, fresh }: { initial: Job; etag: string; fresh: boolean }) {
  const t = useTranslations("editor");
  const jobsT = useTranslations("jobs");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const me = useMe();
  const toast = useToast();
  const router = useRouter();
  const [job, setJob] = useState(initial);
  const [version, setVersion] = useState(etag);
  const [title, setTitle] = useState(initial.title);
  const [descriptions, setDescriptions] = useState({ en: initial.description_en ?? "", fa: initial.description_fa ?? "" });
  const [lang, setLang] = useState<"en" | "fa">(() =>
    locale === "fa" ? (initial.description_fa || !initial.description_en ? "fa" : "en") : initial.description_en || !initial.description_fa ? "en" : "fa",
  );
  const description = descriptions[lang];
  const [basics, setBasics] = useState({
    city: initial.city ?? "",
    remote_type: initial.remote_type,
    employment_type: initial.employment_type,
    headcount: initial.headcount,
    salary_min: initial.salary.min ? String(Math.round(initial.salary.min.amount / 10)) : "",
    salary_max: initial.salary.max ? String(Math.round(initial.salary.max.amount / 10)) : "",
    salary_visible: initial.salary.visible,
    auto_screen: initial.auto_screen,
    auto_ack: initial.auto_ack,
  });
  const [{ criteria, knockouts }, setRows] = useState(() => rowsFrom(initial));
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedAt, setSavedAt] = useState<Date | null>(null);
  const [flags, setFlags] = useState<InclusiveFlag[]>(initial.inclusive_flags);
  const [unresolved, setUnresolved] = useState<InclusiveFlag[]>(initial.unresolved_flags);
  const [draft, setDraft] = useState<AiDraft | null>(null);
  const [drafting, setDrafting] = useState(false);
  const [override, setOverride] = useState<InclusiveFlag | null>(null);
  const [justification, setJustification] = useState("");
  const [confirming, setConfirming] = useState(false);
  const isAdmin = me.role === "owner" || me.role === "admin";

  type Edit = keyof ReturnType<typeof payload>;
  const changed = useRef(new Map<Edit, symbol>());
  const touch = useCallback((...fields: Edit[]) => {
    for (const field of fields) changed.current.set(field, Symbol());
    setDirty(true);
  }, []);

  function payload() {
    const money = (v: string) => (readToman(v) ? { amount: readToman(v) * 10, currency: "IRR" as const } : null);
    return {
      title,
      description_en: descriptions.en,
      description_fa: descriptions.fa,
      city: basics.city || null,
      remote_type: basics.remote_type,
      employment_type: basics.employment_type,
      headcount: Number(basics.headcount) || 1,
      salary: { min: money(basics.salary_min), max: money(basics.salary_max), period: "monthly", visible: basics.salary_visible },
      auto_screen: basics.auto_screen,
      auto_ack: basics.auto_ack,
      criteria: criteria
        .filter((c) => c.text.trim().length >= 2)
        .map(({ id, text, kind, weight, skill_ref }) => ({ id: id ?? null, text, kind, weight, skill_ref: skill_ref ?? null })),
      knockouts: knockouts
        .filter((k) => k.question.trim().length >= 3 && k.justification.trim().length >= 5)
        .map(({ id, question, answer_type, expected, justification: why }) => ({
          id: id ?? null,
          question,
          answer_type,
          expected,
          justification: why,
        })),
    };
  }

  function merge(next: Job) {
    const pending = new Set(changed.current.keys());
    setJob(next);
    setVersion(`"${next.version}"`);
    if (!pending.has("title")) setTitle(next.title);
    setDescriptions((old) => ({
      en: pending.has("description_en") ? old.en : next.description_en ?? "",
      fa: pending.has("description_fa") ? old.fa : next.description_fa ?? "",
    }));
    const rows = rowsFrom(next);
    setRows((old) => ({
      criteria: pending.has("criteria") ? old.criteria : rows.criteria,
      knockouts: pending.has("knockouts") ? old.knockouts : rows.knockouts,
    }));
    setFlags(next.inclusive_flags);
    setUnresolved(next.unresolved_flags);
    setDirty(pending.size > 0);
  }

  async function save(): Promise<boolean> {
    if (saving) return false;
    const sent = new Map(changed.current);
    if (!sent.size) return true;
    const values = payload();
    const body = Object.fromEntries([...sent.keys()].map((field) => [field, values[field]]));
    const path = `/v1/jobs/${job.id}`;
    const patch = (tag: string) => api<Job>(path, { method: "PATCH", body, headers: { "If-Match": tag } });
    setSaving(true);
    try {
      let updated: Job;
      try {
        updated = await patch(version);
      } catch (error) {
        if (!(error instanceof ApiError && error.status === 412 && job.draft?.state === "preparing")) throw error;
        const latest = await api<Job>(path);
        if (!isDraftResult(job, latest)) throw error;
        updated = await patch(`"${latest.version}"`);
      }
      for (const [field, revision] of sent) {
        if (changed.current.get(field) === revision) changed.current.delete(field);
      }
      merge(updated);
      if (sent.has("title")) router.refresh();
      setSavedAt(new Date());
      return changed.current.size === 0;
    } catch (error) {
      if (error instanceof ApiError && error.status === 412) {
        toast.push({ tone: "error", title: t("conflictTitle"), description: t("conflictBody"), duration: 10000, action: { label: t("reload"), onAction: () => router.refresh() } });
      } else {
        toast.push({ tone: "error", title: t("saveFailed"), description: error instanceof ApiError ? error.message : undefined });
      }
      return false;
    } finally {
      setSaving(false);
    }
  }

  const autosave = useEffectEvent(() => void save());

  useEffect(() => {
    if (!dirty) return;
    const id = setTimeout(autosave, 10_000);
    return () => clearTimeout(id);
  }, [dirty, title, descriptions, basics, criteria, knockouts]);

  useEffect(() => {
    function beforeUnload(event: BeforeUnloadEvent) {
      if (dirty) event.preventDefault();
    }
    window.addEventListener("beforeunload", beforeUnload);
    return () => window.removeEventListener("beforeunload", beforeUnload);
  }, [dirty]);

  const preparing = job.draft?.state === "preparing";

  const receive = useEffectEvent((next: Job) => {
    if (!saving && isDraftResult(job, next)) merge(next);
  });

  const look = useEffectEvent(async () => {
    try {
      const next = await api<Job>(`/v1/jobs/${job.id}`);
      receive(next);
    } catch {
      return;
    }
  });

  useEffect(() => {
    if (!preparing) return;
    const id = setInterval(() => void look(), 4_000);
    return () => clearInterval(id);
  }, [preparing]);

  async function prepareAgain() {
    setDrafting(true);
    try {
      if (dirty && !(await save())) return;
      const next = await api<Job>(`/v1/jobs/${job.id}/prepare`, { body: {} });
      setJob(next);
      setVersion(`"${next.version}"`);
    } catch (error) {
      toast.push({ tone: "error", title: t("aiUnavailable"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setDrafting(false);
    }
  }

  async function checkLanguage() {
    if (dirty && !(await save())) return;
    try {
      const res = await api<{ flags: InclusiveFlag[]; unresolved: InclusiveFlag[]; ai_available: boolean }>(`/v1/jobs/${job.id}/inclusive-check`, { body: {} });
      setFlags(res.flags);
      setUnresolved(res.unresolved);
      toast.push({ tone: res.unresolved.length ? "info" : "success", title: res.unresolved.length ? t("flagsFound", { count: res.unresolved.length }) : t("flagsClear") });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  async function aiRewrite() {
    setDrafting(true);
    try {
      const source = description || descriptions[lang === "en" ? "fa" : "en"];
      setDraft(await api<AiDraft>(`/v1/jobs/${job.id}/ai-draft`, { body: { raw_text: source, languages: [lang] } }));
    } catch (error) {
      toast.push({ tone: "error", title: t("aiUnavailable"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setDrafting(false);
    }
  }

  function applyDraft() {
    if (!draft) return;
    setDescriptions((d) => ({ en: draft.description_en || d.en, fa: draft.description_fa || d.fa }));
    const existing = new Set(criteria.map((c) => c.text));
    setRows((r) => ({
      criteria: [
        ...r.criteria,
        ...draft.suggested_criteria
          .filter((c) => !existing.has(c.text))
          .map<CriterionRow>((c) => ({ key: key(), text: c.text, kind: c.kind, weight: c.weight, skill_ref: c.skill_ref, suggested: true })),
      ].slice(0, 15),
      knockouts: r.knockouts.length
        ? r.knockouts
        : draft.suggested_knockouts.map<KnockoutRow>((k) => ({
            key: key(),
            question: k.question,
            answer_type: k.answer_type,
            expected: k.expected,
            justification: k.justification,
          })),
    }));
    setDraft(null);
    if (draft.description_en) touch("description_en");
    if (draft.description_fa) touch("description_fa");
    if (draft.suggested_criteria.some((item) => !existing.has(item.text))) touch("criteria");
    if (!knockouts.length && draft.suggested_knockouts.length) touch("knockouts");
  }

  async function saveOverride() {
    if (!override) return;
    const overrides = [
      ...(job.inclusive_overrides ?? []),
      { category: override.category, text: override.text, justification },
    ];
    try {
      const updated = await api<Job>(`/v1/jobs/${job.id}`, { method: "PATCH", body: { inclusive_overrides: overrides }, headers: { "If-Match": version } });
      setJob(updated);
      setVersion(`"${updated.version}"`);
      setUnresolved(updated.unresolved_flags);
      setOverride(null);
      setJustification("");
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  async function confirmCriteria() {
    setConfirming(true);
    try {
      if (dirty && !(await save())) return;
      const updated = await api<Job>(`/v1/jobs/${job.id}/criteria/confirm`, { body: {} });
      setJob(updated);
      setVersion(`"${updated.version}"`);
      setRows(rowsFrom(updated));
      toast.push({ tone: "success", title: t("confirmed") });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setConfirming(false);
    }
  }

  function updateCriterion(rowKey: string, patch: Partial<CriterionRow>) {
    setRows((r) => ({ ...r, criteria: r.criteria.map((c) => (c.key === rowKey ? { ...c, ...patch } : c)) }));
    touch("criteria");
  }

  function updateKnockout(rowKey: string, patch: Partial<KnockoutRow>) {
    setRows((r) => ({ ...r, knockouts: r.knockouts.map((k) => (k.key === rowKey ? { ...k, ...patch } : k)) }));
    touch("knockouts");
  }

  const comparison = job.draft_comparison;
  const comparing = comparison && draft === comparison.suggestion;
  const preview = (lang === "en" ? draft?.description_en : draft?.description_fa) || draft?.description_en || draft?.description_fa;
  const confirmed = Boolean(job.criteria_confirmed_by);
  const words = description.trim() ? description.trim().split(/\s+/).length : 0;

  return (
    <div className="grid min-w-0 grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
      <div className="flex min-w-0 flex-col gap-6">
        {preparing ? (
          <div className="flex items-start gap-3 rounded-card border border-line bg-surface p-5" role="status" aria-live="polite">
            <Sparkles className="mt-0.5 size-5 shrink-0 animate-pulse text-muted motion-reduce:animate-none" strokeWidth={1.75} aria-hidden />
            <div>
              <p className="font-semibold">{t("preparingTitle")}</p>
              <p className="mt-1 text-sm text-muted">{t("preparingBody")}</p>
            </div>
          </div>
        ) : null}
        {job.draft?.state === "failed" && job.status === "draft" ? (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-line bg-surface p-5" role="status">
            <div className="flex items-start gap-3">
              <ShieldAlert className="mt-0.5 size-5 shrink-0 text-muted" strokeWidth={1.75} aria-hidden />
              <div>
                <p className="font-semibold">{t("draftFailedTitle")}</p>
                <p className="mt-1 text-sm text-muted">{t("draftFailedBody")}</p>
              </div>
            </div>
            <Button variant="soft" size="sm" onClick={prepareAgain} loading={drafting} icon={<Wand2 className="size-4" strokeWidth={1.75} aria-hidden />}>
              {t("prepareAgain")}
            </Button>
          </div>
        ) : null}
        {(fresh || comparison) && job.draft?.state === "ready" ? (
          <div className="rounded-card border border-line bg-surface p-5" role="status">
            <p className="flex items-center gap-2 font-semibold">
              <Sparkles className="size-5 text-violet-700 dark:text-[#c4b5fd]" strokeWidth={1.75} aria-hidden />
              {t("freshTitle")}
            </p>
            <p className="mt-1 text-sm text-muted">
              {comparison && comparison.based_on_title !== title
                ? t("olderTitle", { title: comparison.based_on_title })
                : t("freshBody")}
            </p>
            {comparison ? (
              <Button variant="soft" size="sm" className="mt-3" onClick={() => setDraft(comparison.suggestion)}
                icon={<ListChecks className="size-4" aria-hidden />}>
                {t("compare")}
              </Button>
            ) : null}
          </div>
        ) : null}

        <Card>
          <CardHeader
            className="flex-wrap [&>div:last-child]:max-w-full [&>div:last-child]:flex-wrap"
            title={t("copy")}
            description={t("copyHint")}
            action={
              <>
                <Button variant="ghost" size="sm" onClick={checkLanguage} icon={<ShieldAlert className="size-4" strokeWidth={1.75} aria-hidden />}>
                  {t("checkLanguage")}
                </Button>
                <Button variant="soft" size="sm" onClick={aiRewrite} loading={drafting} icon={<Wand2 className="size-4" strokeWidth={1.75} aria-hidden />}>
                  {t("aiRewrite")}
                </Button>
              </>
            }
          />
          <CardBody className="flex flex-col gap-4">
            <Field label={t("title")} required>
              {(p) => (
                <Input
                  {...p}
                  value={title}
                  onChange={(e) => {
                    setTitle(e.target.value);
                    touch("title");
                  }}
                />
              )}
            </Field>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="text-sm font-medium">{t("description")}</span>
              <div role="group" aria-label={t("descriptionLanguage")} className="inline-flex rounded-xl border border-line bg-surface-2 p-0.5 text-sm">
                {(["en", "fa"] as const).map((code) => (
                  <button
                    key={code}
                    type="button"
                    aria-pressed={lang === code}
                    lang={code}
                    onClick={() => setLang(code)}
                    className={`rounded-lg px-3 py-1 transition-colors ${lang === code ? "bg-surface font-semibold shadow-soft" : "text-muted hover:text-fg"}`}
                  >
                    {code === "en" ? "English" : "فارسی"}
                  </button>
                ))}
              </div>
            </div>
            <Field label={<span className="sr-only">{t("description")}</span>} hint={t("words", { count: words })}>
              {(p) => (
                <Textarea
                  {...p}
                  value={description}
                  rows={16}
                  lang={lang}
                  dir={lang === "fa" ? "rtl" : "ltr"}
                  className="font-normal leading-8"
                  onChange={(e) => {
                    const value = e.target.value;
                    setDescriptions((d) => ({ ...d, [lang]: value }));
                    touch(`description_${lang}`);
                  }}
                />
              )}
            </Field>
            <Refine
              key={lang}
              surface="job_description"
              field="Job description shown to applicants"
              facts={{ title, city: basics.city || null, employment_type: basics.employment_type, remote_type: basics.remote_type, requirements: criteria.map((c) => c.text).filter(Boolean).slice(0, 12) }}
              actions={["clearer", "shorten", "inclusive", "fix", "translate_fa", "translate_en"]}
              value={description}
              onChange={(text) => {
                setDescriptions((d) => ({ ...d, [lang]: text }));
                touch(`description_${lang}`);
              }}
            />
            {unresolved.length > 0 ? (
              <div className="rounded-xl border border-copper/40 bg-copper/5 p-4" role="region" aria-label={t("flagsTitle")}>
                <p className="flex items-center gap-2 font-bold text-copper-700 dark:text-copper">
                  <CircleAlert className="size-5" strokeWidth={1.75} aria-hidden />
                  {t("flagsTitle")}
                </p>
                <p className="mt-1 text-sm text-muted">{t("flagsBody")}</p>
                <ul className="mt-3 flex flex-col gap-2">
                  {unresolved.map((f) => (
                    <li key={`${f.category}-${f.text}`} className="flex flex-col gap-2 rounded-xl bg-surface p-3 sm:flex-row sm:items-start">
                      <Badge tone="copper" className="shrink-0">
                        {t(`categories.${f.category}`)}
                      </Badge>
                      <div className="min-w-0 flex-1 text-sm">
                        <p>
                          {locale === "fa" ? "«" : "“"}
                          <mark className="rounded bg-copper/20 px-1 text-fg">{f.text}</mark>
                          {locale === "fa" ? "»" : "”"}
                        </p>
                        <p className="mt-1 text-muted">{f.suggestion}</p>
                      </div>
                      {isAdmin ? (
                        <Button variant="ghost" size="sm" onClick={() => setOverride(f)}><Pencil aria-hidden />
                          {t("override")}
                        </Button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : flags.length ? (
              <p className="flex items-center gap-2 text-sm text-success-700 dark:text-success">
                <CheckCircle2 className="size-4" aria-hidden />
                {t("flagsResolved")}
              </p>
            ) : null}
          </CardBody>
        </Card>

        <Card id="criteria">
          <CardHeader
            className="flex-wrap [&>div:last-child]:max-w-full [&>div:last-child]:flex-wrap"
            title={t("criteria")}
            description={t("criteriaHint")}
            icon={<ListChecks className="size-5" strokeWidth={1.75} aria-hidden />}
            action={
              confirmed ? (
                <Badge tone="success">
                  <CheckCircle2 className="size-3.5" aria-hidden />
                  {t("confirmedBadge")}
                </Badge>
              ) : job.capabilities.confirm_criteria ? (
                <Button variant="solid" size="sm" onClick={confirmCriteria} loading={confirming} disabled={!criteria.length}>
                  {t("confirm")}
                </Button>
              ) : (
                <Badge tone="copper">{t("notConfirmed")}</Badge>
              )
            }
          />
          <CardBody className="flex flex-col gap-3">
            {criteria.length === 0 ? <p className="text-sm text-muted">{t("noCriteria")}</p> : null}
            <ul className="flex flex-col gap-2">
              {criteria.map((c, index) => (
                <li key={c.key} className={cn("flex flex-col gap-2 rounded-xl border p-3 sm:flex-row sm:items-center", c.suggested ? "border-dashed border-accent/40 bg-accent/[0.03]" : "border-line")}>
                  <span className="hidden w-6 shrink-0 text-center text-sm tabular-nums text-muted sm:block">{index + 1}</span>
                  <label className="sr-only" htmlFor={`${c.key}-text`}>
                    {t("criterionText")}
                  </label>
                  <Input id={`${c.key}-text`} value={c.text} onChange={(e) => updateCriterion(c.key, { text: e.target.value })} className="flex-1" />
                  <div className="flex items-center gap-2">
                    <div role="radiogroup" aria-label={t("kind")} className="inline-flex rounded-control bg-fg/5 p-0.5">
                      {(["must", "nice"] as const).map((k) => (
                        <button
                          key={k}
                          type="button"
                          role="radio"
                          aria-checked={c.kind === k}
                          onClick={() => updateCriterion(c.key, { kind: k })}
                          className={cn("h-7 rounded-[0.4375rem] px-3 text-xs font-semibold", c.kind === k ? (k === "must" ? "bg-flow text-white" : "bg-surface shadow-sm") : "text-muted")}
                        >
                          {t(`kinds.${k}`)}
                        </button>
                      ))}
                    </div>
                    <label className="sr-only" htmlFor={`${c.key}-weight`}>
                      {t("weight")}
                    </label>
                    <Select id={`${c.key}-weight`} value={c.weight} onChange={(e) => updateCriterion(c.key, { weight: Number(e.target.value) })} className="h-8 w-20 text-xs">
                      {[1, 2, 3].map((w) => (
                        <option key={w} value={w}>
                          {t("weightValue", { value: w })}
                        </option>
                      ))}
                    </Select>
                    <button
                      type="button"
                      onClick={() => {
                        setRows((r) => ({ ...r, criteria: r.criteria.filter((x) => x.key !== c.key) }));
                        touch("criteria");
                      }}
                      className="grid size-8 place-items-center rounded-full text-muted hover:bg-red-copper/10 hover:text-red-copper"
                      aria-label={t("removeCriterion")}
                    >
                      <Trash2 className="size-4" strokeWidth={1.75} aria-hidden />
                    </button>
                  </div>
                </li>
              ))}
            </ul>
            <Button
              variant="ghost"
              size="sm"
              className="self-start"
              disabled={criteria.length >= 15}
              onClick={() => {
                setRows((r) => ({ ...r, criteria: [...r.criteria, { key: key(), text: "", kind: "must", weight: 2 }] }));
                touch("criteria");
              }}
              icon={<Plus className="size-4" aria-hidden />}
            >
              {t("addCriterion")}
            </Button>

            <div className="mt-4 border-t border-line pt-4">
              <SectionTitle as="h3" className="font-bold">{t("knockouts")}</SectionTitle>
              <p className="mt-0.5 text-sm text-muted">{t("knockoutsHint")}</p>
              <ul className="mt-3 flex flex-col gap-3">
                {knockouts.map((k) => (
                  <li key={k.key} className="grid gap-3 rounded-xl border border-line p-3 sm:grid-cols-[1fr_9rem_auto]">
                    <Field label={t("question")}>{(p) => <Input {...p} value={k.question} onChange={(e) => updateKnockout(k.key, { question: e.target.value })} />}</Field>
                    <Field label={t("expected")}>
                      {(p) => (
                        <Select {...p} value={String(k.expected)} onChange={(e) => updateKnockout(k.key, { expected: e.target.value === "true", answer_type: "yes_no" })}>
                          <option value="true">{common("yes")}</option>
                          <option value="false">{common("no")}</option>
                        </Select>
                      )}
                    </Field>
                    <button
                      type="button"
                      onClick={() => {
                        setRows((r) => ({ ...r, knockouts: r.knockouts.filter((x) => x.key !== k.key) }));
                        touch("knockouts");
                      }}
                      className="grid size-10 place-items-center self-end rounded-full text-muted hover:bg-red-copper/10 hover:text-red-copper"
                      aria-label={t("removeKnockout")}
                    >
                      <Trash2 className="size-4" strokeWidth={1.75} aria-hidden />
                    </button>
                    <Field label={t("justification")} hint={t("justificationHint")} className="sm:col-span-3" required>
                      {(p) => <Input {...p} value={k.justification} onChange={(e) => updateKnockout(k.key, { justification: e.target.value })} />}
                    </Field>
                  </li>
                ))}
              </ul>
              <Button
                variant="ghost"
                size="sm"
                className="mt-2"
                disabled={knockouts.length >= 5}
                onClick={() => {
                  setRows((r) => ({ ...r, knockouts: [...r.knockouts, { key: key(), question: "", answer_type: "yes_no", expected: true, justification: "" }] }));
                  touch("knockouts");
                }}
                icon={<Plus className="size-4" aria-hidden />}
              >
                {t("addKnockout")}
              </Button>
            </div>
          </CardBody>
        </Card>
      </div>

      <aside className="flex min-w-0 flex-col gap-4 xl:sticky xl:top-20 xl:self-start">
        <div className="surface-card flex flex-col gap-3 p-4">
          <div className="flex items-center justify-between text-sm">
            <span className={cn("flex items-center gap-2", dirty ? "text-copper-700 dark:text-copper" : "text-muted")}>
              <span className={cn("size-2 rounded-full", dirty ? "bg-copper" : "bg-success")} aria-hidden />
              {saving ? common("saving") : dirty ? t("unsaved") : savedAt ? t("savedAgo", { when: relativeTime(savedAt, locale) }) : t("upToDate")}
            </span>
            <Button variant="solid" size="sm" onClick={save} loading={saving} disabled={!dirty}>
              {common("save")}
            </Button>
          </div>
          <Link href={`/jobs/${job.id}/publish`} className={buttonClass({ variant: "primary", className: "w-full" })}>
            {t("toPublish")}
            <ArrowLeft className="size-4 ltr:rotate-180" aria-hidden />
          </Link>
        </div>
        <div className="surface-card flex flex-col gap-4 p-5">
          <h2 className="font-bold"><FileText aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("basics")}</h2>
          <Field label={t("city")}>
            {(p) => (
              <Input
                {...p}
                value={basics.city}
                onChange={(e) => {
                  setBasics((b) => ({ ...b, city: e.target.value }));
                  touch("city");
                }}
              />
            )}
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={t("remote")}>
              {(p) => (
                <Select
                  {...p}
                  value={basics.remote_type}
                  onChange={(e) => {
                    setBasics((b) => ({ ...b, remote_type: e.target.value }));
                    touch("remote_type");
                  }}
                >
                  {["onsite", "hybrid", "remote"].map((v) => (
                    <option key={v} value={v}>
                      {jobsT(`remote.${v}`)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("employment")}>
              {(p) => (
                <Select
                  {...p}
                  value={basics.employment_type}
                  onChange={(e) => {
                    setBasics((b) => ({ ...b, employment_type: e.target.value }));
                    touch("employment_type");
                  }}
                >
                  {["full_time", "part_time", "contract", "internship"].map((v) => (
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
              {(p) => (
                <Input
                  {...p}
                  dir="ltr"
                  inputMode="numeric"
                  value={basics.salary_min}
                  onChange={(e) => {
                    setBasics((b) => ({ ...b, salary_min: e.target.value }));
                    touch("salary");
                  }}
                />
              )}
            </Field>
            <Field label={t("salaryMax")} hint={t("toman")}>
              {(p) => (
                <Input
                  {...p}
                  dir="ltr"
                  inputMode="numeric"
                  value={basics.salary_max}
                  onChange={(e) => {
                    setBasics((b) => ({ ...b, salary_max: e.target.value }));
                    touch("salary");
                  }}
                />
              )}
            </Field>
          </div>
          <PayNote low={basics.salary_min} high={basics.salary_max} />
          {(
            [
              ["salary_visible", t("salaryVisible")],
              ["auto_screen", t("autoScreen")],
              ["auto_ack", t("autoAck")],
            ] as const
          ).map(([field, label]) => (
            <div key={field} className="flex items-center justify-between gap-3 text-sm">
              <span>{label}</span>
              <Switch
                checked={Boolean(basics[field])}
                label={label}
                onChange={(value) => {
                  setBasics((b) => ({ ...b, [field]: value }));
                  touch(field === "salary_visible" ? "salary" : field);
                }}
              />
            </div>
          ))}
          <Field label={t("headcount")}>
            {(p) => (
              <Input
                {...p}
                type="number"
                min={1}
                value={basics.headcount}
                onChange={(e) => {
                  setBasics((b) => ({ ...b, headcount: Number(e.target.value) }));
                  touch("headcount");
                }}
              />
            )}
          </Field>
        </div>
      </aside>

      <Dialog
        open={draft !== null}
        onClose={() => setDraft(null)}
        title={t("draftTitle")}
        closeLabel={common("close")}
        description={draft?.prompt_version ? t("draftVersion", { version: draft.prompt_version }) : undefined}
        size="lg"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDraft(null)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button variant="primary" onClick={applyDraft} disabled={!draft?.available}><Check aria-hidden />
              {t("applyDraft")}
            </Button>
          </>
        }
      >
        {draft && !draft.available ? (
          <p className="text-sm text-muted">{t("aiUnavailable")}</p>
        ) : draft ? (
          <div className="flex flex-col gap-4">
            {draft.missing_fields.length ? (
              <p className="rounded-xl bg-copper/10 p-3 text-sm">{t("missing", { fields: draft.missing_fields.map((f) => t(`fields.${f}`)).join(locale === "fa" ? "، " : ", ") })}</p>
            ) : null}
            {comparing ? (
              <p className="text-sm text-muted">{t("keepTitle", { title })}</p>
            ) : null}
            <div className="grid gap-3 sm:grid-cols-2">
              <section className="min-w-0 rounded-xl border border-line p-4">
                <h3 className="text-sm font-bold">{t("currentCopy")}</h3>
                <p dir="auto" className="mt-2 max-h-64 overflow-y-auto whitespace-pre-wrap text-sm leading-7 [overflow-wrap:anywhere]">
                  {description || "—"}
                </p>
              </section>
              <section className="min-w-0 rounded-xl bg-surface-2 p-4">
                <h3 className="text-sm font-bold">{t("draftPreview")}</h3>
                <p dir="auto" tabIndex={0} aria-label={t("draftPreview")}
                  className="mt-2 max-h-64 overflow-y-auto whitespace-pre-wrap text-sm leading-7 [overflow-wrap:anywhere] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus">
                  {preview || "—"}
                </p>
              </section>
            </div>
            {comparing && comparison.original_text !== description ? (
              <details className="text-sm">
                <summary className="cursor-pointer font-medium">{t("originalNotes")}</summary>
                <p dir="auto" className="mt-2 max-h-48 overflow-y-auto whitespace-pre-wrap leading-7 [overflow-wrap:anywhere]">{comparison.original_text}</p>
              </details>
            ) : null}
            <div>
              <p className="mb-2 text-sm font-bold">{t("suggestedCriteria")}</p>
              <ul className="flex flex-wrap gap-2">
                {draft.suggested_criteria.map((c) => (
                  <li key={c.text}>
                    <Badge tone={c.kind === "must" ? "violet" : "neutral"}>{c.text}</Badge>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        ) : null}
      </Dialog>

      <Dialog
        open={override !== null}
        onClose={() => setOverride(null)}
        title={t("overrideTitle")}
        description={t("overrideBody")}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setOverride(null)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button variant="solid" onClick={saveOverride} disabled={justification.trim().length < 10}><Check aria-hidden />
              {t("overrideSave")}
            </Button>
          </>
        }
      >
        <Field label={t("overrideReason")} hint={t("overrideHint")}>
          {(p) => <Textarea {...p} value={justification} onChange={(e) => setJustification(e.target.value)} rows={4} />}
        </Field>
      </Dialog>
    </div>
  );
}
