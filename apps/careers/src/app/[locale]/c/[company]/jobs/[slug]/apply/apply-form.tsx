"use client";

import { Checkbox, Input, Select, Textarea } from "@resana/ui/input";
import { Field } from "@resana/ui/field";
import { Progress } from "@resana/ui/feedback";
import { FileText, RotateCcw, ShieldCheck, Sparkles, Trash2, UploadCloud } from "lucide-react";
import { useTranslations } from "next-intl";
import { useActionState, useMemo, useRef } from "react";
import { Notice } from "@/components/notice";
import { SubmitButton } from "@/components/submit-button";
import { useDraft } from "@/hooks/use-draft";
import { useProofOfWork } from "@/hooks/use-proof-of-work";
import { useResumeUpload } from "@/hooks/use-resume-upload";
import { type ApplyContext, type ApplyState, questionKey, TEXT_FIELDS } from "@/lib/apply";
import type { FieldKey, FormField, TextChallenge } from "@/lib/types";
import { submitApplication } from "./actions";

const ACCEPT = ".pdf,.doc,.docx,.rtf,.jpg,.jpeg,.png,.heic,.txt,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,image/*";

export function ApplyForm({ context, fields, challenge }: { context: ApplyContext; fields: FormField[]; challenge: TextChallenge | null }) {
  const t = useTranslations("apply");
  const te = useTranslations("errors");
  const tc = useTranslations("common");
  const [state, action] = useActionState(submitApplication.bind(null, context), { status: "idle", values: {} } satisfies ApplyState);
  const form = useRef<HTMLFormElement>(null);
  const work = useProofOfWork();
  const { state: upload, inputRef, upload: start, reset, retry } = useResumeUpload("job", context.jobId);
  const draftFields = useMemo(() => [...TEXT_FIELDS, ...context.questions.map((q) => questionKey(q.id))], [context.questions]);
  const restored = useDraft(form, context.jobId, draftFields, state.status === "idle");
  const enabled = new Map(fields.map((field) => [field.key, field.required ?? false]));
  const has = (key: FieldKey) => enabled.has(key) || key === "name" || key === "phone";
  const required = (key: FieldKey) => enabled.get(key) ?? (key === "name" || key === "phone");
  const values = state.values;
  const errorFor = (key: string) => (state.field === key ? te(te.has(key) ? key : "validation-error") : undefined);
  const generalError = state.status === "error" && state.error && !["name", "phone", "email", "resume", "consent", "question"].includes(state.error) ? state.error : null;
  const localized = (fa: string, en?: string | null) => (context.locale === "en" ? en || fa : fa);
  const solved = work.status === "solved";

  return (
    <form ref={form} action={action} className="grid gap-8" noValidate={false}>
      {restored ? <Notice tone="info">{t("draftRestored")}</Notice> : null}
      {generalError ? <Notice tone="error">{te.has(generalError) ? te(generalError) : te("generic")}</Notice> : null}

      <fieldset className="grid gap-4">
        <legend className="mb-2 text-lg font-bold">{t("you")}</legend>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t("name")} required error={errorFor("name")}>
            {(p) => <Input {...p} name="name" autoComplete="name" required minLength={2} defaultValue={values.name} />}
          </Field>
          <Field label={t("phone")} hint={t("phoneHint")} required error={errorFor("phone")}>
            {(p) => <Input {...p} name="phone" type="tel" inputMode="tel" autoComplete="tel" dir="ltr" required defaultValue={values.phone} placeholder="0912 123 4567" />}
          </Field>
          {has("email") ? (
            <Field label={t("email")} required={required("email")} error={errorFor("email")}>
              {(p) => <Input {...p} name="email" type="email" autoComplete="email" dir="ltr" required={required("email")} defaultValue={values.email} />}
            </Field>
          ) : null}
          {has("city") ? (
            <Field label={t("city")} required={required("city")}>
              {(p) => <Input {...p} name="city" autoComplete="address-level2" required={required("city")} defaultValue={values.city} />}
            </Field>
          ) : null}
          {has("linkedin") ? (
            <Field label={t("linkedin")} required={required("linkedin")}>
              {(p) => <Input {...p} name="linkedin" type="url" dir="ltr" required={required("linkedin")} defaultValue={values.linkedin} placeholder="https://linkedin.com/in/…" />}
            </Field>
          ) : null}
          {has("portfolio") ? (
            <Field label={t("portfolio")} required={required("portfolio")}>
              {(p) => <Input {...p} name="portfolio" type="url" dir="ltr" required={required("portfolio")} defaultValue={values.portfolio} placeholder="https://" />}
            </Field>
          ) : null}
        </div>

        {has("resume") ? (
          <Field label={t("resume")} hint={t("resumeHint")} required={required("resume")} error={errorFor("resume")}>
            {(p) => (
              <div className="grid gap-2">
                <label className="relative flex cursor-pointer items-center gap-3 rounded-xl border border-dashed border-line bg-surface-2 p-4 transition-colors hover:border-brand/50 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-fg">
                  {upload.status === "done" ? <FileText className="size-6 text-brand" aria-hidden /> : <UploadCloud className="size-6 text-muted" aria-hidden />}
                  <span className="min-w-0 flex-1 wrap-anywhere text-sm" aria-live="polite">
                    {upload.status === "done" ? t("resumeReady", { name: upload.name }) : t("resumeChoose")}
                  </span>
                  <input
                    {...p}
                    ref={inputRef}
                    type="file"
                    name={upload.status === "done" ? undefined : "resume"}
                    accept={ACCEPT}
                    className="absolute inset-0 size-full cursor-pointer opacity-0 file:cursor-pointer"
                    required={required("resume") && upload.status !== "done"}
                    onChange={(event) => {
                      const file = event.currentTarget.files?.[0];
                      if (file) void start(file);
                      else reset();
                    }}
                  />
                </label>
                {upload.status === "uploading" ? (
                  <div className="grid gap-1">
                    <Progress value={upload.percent} label={t("resumeUploading", { percent: upload.percent })} />
                    <span className="text-xs text-muted" aria-live="polite">
                      {upload.retrying ? t("resumeRetry") : t("resumeUploading", { percent: upload.percent })}
                    </span>
                  </div>
                ) : null}
                {upload.status === "failed" ? <span className="text-xs text-danger-700 dark:text-red-copper" role="alert">{te.has(upload.code) ? te(upload.code) : t("resumeFailed")}</span> : null}
                {upload.status !== "idle" ? (
                  <div className="flex flex-wrap gap-3 text-sm">
                    {upload.status === "failed" && upload.code === "platform-unavailable" ? (
                      <button type="button" className="inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 font-medium hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg" onClick={retry}>
                        <RotateCcw className="size-4" aria-hidden />
                        {te("retry")}
                      </button>
                    ) : null}
                    <button type="button" className="inline-flex min-h-11 items-center gap-1.5 rounded-md px-2 font-medium hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg" onClick={reset}>
                      <Trash2 className="size-4" aria-hidden />
                      {t("resumeRemove")}
                    </button>
                  </div>
                ) : null}
                {upload.status === "done" ? (
                  <>
                    <input type="hidden" name="resume_upload_id" value={upload.uploadId} />
                    <input type="hidden" name="resume_name" value={upload.name} />
                    <input type="hidden" name="resume_type" value={upload.type} />
                    <input type="hidden" name="resume_size" value={upload.size} />
                  </>
                ) : null}
              </div>
            )}
          </Field>
        ) : null}

        {has("cover_letter") ? (
          <Field label={t("coverLetter")} required={required("cover_letter")}>
            {(p) => <Textarea {...p} name="cover_letter" rows={4} maxLength={5000} required={required("cover_letter")} defaultValue={values.cover_letter} />}
          </Field>
        ) : null}
      </fieldset>

      {context.questions.length ? (
        <fieldset className="grid gap-4">
          <legend className="mb-2 text-lg font-bold">{t("questions")}</legend>
          {state.field === "question" ? <Notice tone="error">{te("question")}</Notice> : null}
          {context.questions
            .filter((q) => q.type !== "file")
            .map((question) => {
              const name = questionKey(question.id);
              const label = localized(question.label_fa, question.label_en);
              if (question.type === "yes_no") {
                return (
                  <div key={question.id} role="radiogroup" aria-label={label} className="grid gap-2">
                    <span className="text-sm font-medium">
                      {label}
                      {question.required ? <span className="ms-1 text-red-copper" aria-hidden>*</span> : null}
                    </span>
                    <div className="flex gap-3">
                      {(["yes", "no"] as const).map((option) => (
                        <label key={option} className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-line bg-surface px-4 py-2 text-sm has-[:checked]:border-brand has-[:checked]:bg-brand/10">
                          <input type="radio" name={name} value={option} required={question.required} defaultChecked={values[name] === option} className="accent-[var(--brand)]" />
                          {tc(option)}
                        </label>
                      ))}
                    </div>
                  </div>
                );
              }
              if (question.type === "choice") {
                return (
                  <Field key={question.id} label={label} required={question.required}>
                    {(p) => (
                      <Select {...p} name={name} required={question.required} defaultValue={values[name] ?? ""}>
                        <option value="">{t("choose")}</option>
                        {(question.options ?? []).map((option) => <option key={option} value={option}>{option}</option>)}
                      </Select>
                    )}
                  </Field>
                );
              }
              return (
                <Field key={question.id} label={label} required={question.required}>
                  {(p) =>
                    question.type === "number" ? (
                      <Input {...p} name={name} inputMode="decimal" required={question.required} defaultValue={values[name]} />
                    ) : (
                      <Textarea {...p} name={name} rows={3} required={question.required} defaultValue={values[name]} />
                    )
                  }
                </Field>
              );
            })}
        </fieldset>
      ) : null}

      <fieldset className="grid gap-4 rounded-xl border border-line bg-surface-2 p-5">
        <legend className="px-1 text-lg font-bold">{t("consentTitle")}</legend>
        <p className="flex items-start gap-2 text-sm text-muted">
          <Sparkles className="mt-0.5 size-4 shrink-0 text-violet" aria-hidden />
          {t("aiNotice")}
        </p>
        <Checkbox name="ai_notice_seen" value="yes" required defaultChecked={values.ai_notice_seen === "yes"} label={t("aiNoticeAccept")} aria-invalid={state.field === "consent" || undefined} />
        {state.field === "consent" ? <span className="text-xs text-danger-700 dark:text-red-copper" role="alert">{te("consent")}</span> : null}
        <div>
          <Checkbox name="talent_pool" value="yes" defaultChecked={values.talent_pool === "yes"} label={t("talentPool")} />
          <p className="ms-6.5 mt-1 text-xs text-muted">{t("talentPoolHint")}</p>
        </div>
      </fieldset>

      <div className="grid gap-3">
        {solved ? (
          <>
            <input type="hidden" name="captcha_token" value={work.solution} />
            <p className="flex items-center gap-2 text-sm text-success-700 dark:text-success" aria-live="polite">
              <ShieldCheck className="size-4" aria-hidden />
              {t("captchaDone")}
            </p>
          </>
        ) : challenge ? (
          <div className="grid gap-2">
            {work.status === "working" ? <p className="text-xs text-muted" aria-live="polite">{t("captchaWorking")}</p> : null}
            <input type="hidden" name="captcha_text_token" value={challenge.token} />
            <Field label={`${t("captchaTitle")}: ${challenge.question}`} required>
              {(p) => <Input {...p} name="captcha_answer" inputMode="numeric" autoComplete="off" required={work.status !== "working"} className="max-w-32" dir="ltr" />}
            </Field>
          </div>
        ) : null}
        <SubmitButton pendingLabel={t("submitting")} className="h-12 w-full text-base sm:w-auto sm:min-w-56" disabled={upload.status === "uploading" || (upload.status === "failed" && upload.code === "unsupported-file")}>
          {t("submit")}
        </SubmitButton>
      </div>
    </form>
  );
}
