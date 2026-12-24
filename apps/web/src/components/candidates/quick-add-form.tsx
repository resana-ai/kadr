"use client";

import { Button, buttonClass } from "@resana/ui/button";
import { Progress } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Select } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { CheckCircle2, Megaphone, UserPlus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { FilePicker } from "@/components/file-picker";
import { JobPicker } from "@/components/job-picker";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

const SOURCES = ["manual", "quick_add", "referral", "email", "board"] as const;

function upload(file: File, onProgress: (percent: number) => void): Promise<string> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/uploads?purpose=resume");
    xhr.setRequestHeader("Content-Type", file.type || "application/octet-stream");
    xhr.setRequestHeader("X-Upload-Name", encodeURIComponent(file.name));
    xhr.upload.onprogress = (event) => event.lengthComputable && onProgress(Math.round((event.loaded / event.total) * 100));
    xhr.onload = () => (xhr.status === 201 ? resolve((JSON.parse(xhr.responseText) as { upload_id: string }).upload_id) : reject(new Error(xhr.responseText)));
    xhr.onerror = () => reject(new Error("upload failed"));
    xhr.send(file);
  });
}

export function QuickAddForm({ initialJob }: { initialJob?: { id: string; title: string } }) {
  const t = useTranslations("quickAdd");
  const toast = useToast();
  const [jobId, setJobId] = useState(initialJob?.id ?? "");
  const [form, setForm] = useState({ name: "", email: "", phone: "", city: "", headline: "", source: "manual" as (typeof SOURCES)[number] });
  const [file, setFile] = useState<File | null>(null);
  const [percent, setPercent] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<{ job: string; application: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const ready = jobId && form.name.trim().length >= 2 && (form.email.trim() || form.phone.trim());

  function set<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      let resumeFileId: string | null = null;
      if (file) {
        setPercent(0);
        resumeFileId = await upload(file, setPercent);
      }
      const res = await api<{ application_id: string }>(`/v1/jobs/${jobId}/applications`, {
        method: "POST",
        body: {
          name: form.name.trim(),
          email: form.email.trim() || null,
          phone: form.phone.trim() || null,
          city: form.city.trim() || null,
          headline: form.headline.trim() || null,
          source: form.source,
          resume_file_id: resumeFileId,
          resume_name: file?.name ?? null,
          resume_type: file?.type || null,
        },
      });
      toast.push({ tone: "success", title: t("added") });
      setDone({ job: jobId, application: res.application_id });
      setForm({ name: "", email: "", phone: "", city: "", headline: "", source: form.source });
      setFile(null);
    } catch (err) {
      const duplicate = err instanceof ApiError && err.status === 409;
      const message = duplicate ? t(err.problem.same_contact === true ? "sameContact" : "duplicate") : err instanceof ApiError ? err.message : t("failed");
      setError(message);
      if (duplicate && err instanceof ApiError && typeof err.problem.existing_application_id === "string") {
        setDone({ job: jobId, application: err.problem.existing_application_id });
      }
    } finally {
      setBusy(false);
      setPercent(null);
    }
  }

  return (
    <form onSubmit={submit} className="grid gap-5 sm:grid-cols-2" noValidate>
      <Field label={t("job")} required className="sm:col-span-2">
        {(p) => (
          <JobPicker
            {...p}
            label={t("job")}
            placeholder={t("chooseJob")}
            selected={initialJob ? { id: initialJob.id, label: initialJob.title } : null}
            onPick={(job) => setJobId(job?.id ?? "")}
            required
          />
        )}
      </Field>
      <Field label={t("name")} required className="sm:col-span-2">
        {(p) => <Input {...p} value={form.name} onChange={(e) => set("name", e.target.value)} autoComplete="off" required minLength={2} />}
      </Field>
      <Field label={t("email")} hint={t("contactHint")}>
        {(p) => <Input {...p} type="email" dir="ltr" value={form.email} onChange={(e) => set("email", e.target.value)} />}
      </Field>
      <Field label={t("phone")}>
        {(p) => <Input {...p} type="tel" dir="ltr" inputMode="tel" placeholder="0912 123 4567" value={form.phone} onChange={(e) => set("phone", e.target.value)} />}
      </Field>
      <Field label={t("city")}>{(p) => <Input {...p} value={form.city} onChange={(e) => set("city", e.target.value)} />}</Field>
      <Field label={t("headline")}>{(p) => <Input {...p} value={form.headline} onChange={(e) => set("headline", e.target.value)} />}</Field>
      <Field label={t("source")} icon={<Megaphone size={16} />} className="sm:col-span-2">
        {(p) => (
          <Select {...p} value={form.source} onChange={(e) => set("source", e.target.value as (typeof SOURCES)[number])}>
            {SOURCES.map((s) => (
              <option key={s} value={s}>
                {t(`sources.${s}`)}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field label={t("resume")} className="sm:col-span-2">
        {(p) => (
          <FilePicker {...p} accept=".pdf,.doc,.docx,.rtf,image/*" onPick={setFile} />
        )}
      </Field>
      {percent !== null ? <Progress value={percent} label={t("uploading", { percent })} className="sm:col-span-2" /> : null}
      {error ? (
        <p role="alert" className="rounded-xl bg-red-copper/10 px-4 py-3 text-sm text-danger-700 sm:col-span-2 dark:text-red-copper">
          {error}
        </p>
      ) : null}
      {done ? (
        <p role="status" className="flex flex-wrap items-center gap-3 rounded-xl bg-success/10 px-4 py-3 text-sm sm:col-span-2">
          <CheckCircle2 className="size-4 text-success-700 dark:text-success" aria-hidden />
          {error ? null : <span>{t("added")}</span>}
          <Link href={`/jobs/${done.job}/pipeline?app=${done.application}`} className={buttonClass({ variant: "ghost", size: "sm" })}>
            {t("open")}
          </Link>
        </p>
      ) : null}
      <Button type="submit" variant="primary" size="lg" loading={busy} disabled={!ready} className="sm:col-span-2 sm:justify-self-start" icon={<UserPlus className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("submit")}
      </Button>
    </form>
  );
}
