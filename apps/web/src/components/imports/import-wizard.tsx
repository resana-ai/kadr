"use client";

import { Button } from "@resana/ui/button";
import { Progress } from "@resana/ui/feedback";
import { Select } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { cn } from "@resana/ui/cn";
import { SectionTitle } from "@resana/ui/section-title";
import { FileArchive, FileSpreadsheet, Upload } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";
import { FilePicker } from "@/components/file-picker";
import { JobPicker } from "@/components/job-picker";
import { useRouter } from "@/i18n/navigation";
import { api, newIdempotencyKey } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

const FIELDS = ["ignore", "name", "email", "phone", "city", "stage", "applied_at"] as const;

interface Preview {
  columns: string[];
  rows: Record<string, string>[];
  total: number;
}

function guess(column: string): (typeof FIELDS)[number] {
  const c = column.toLowerCase();
  if (/name|نام/.test(c)) return "name";
  if (/mail|ایمیل/.test(c)) return "email";
  if (/phone|mobile|tel|تلفن|موبایل|همراه/.test(c)) return "phone";
  if (/city|شهر/.test(c)) return "city";
  if (/stage|مرحله/.test(c)) return "stage";
  if (/date|applied|تاریخ/.test(c)) return "applied_at";
  return "ignore";
}

export function uploadWithProgress(file: File, onProgress: (percent: number) => void): Promise<string> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/uploads?purpose=import");
    xhr.setRequestHeader("Content-Type", file.type || "application/zip");
    xhr.setRequestHeader("X-Upload-Name", encodeURIComponent(file.name));
    xhr.upload.onprogress = (event) => event.lengthComputable && onProgress(Math.round((event.loaded / event.total) * 100));
    xhr.timeout = 600000;
    const failed = () => reject(new ApiError({ status: xhr.status || 0 }));
    xhr.onload = () => {
      if (xhr.status !== 201) return failed();
      try {
        const { upload_id: id } = JSON.parse(xhr.responseText) as { upload_id?: unknown };
        if (typeof id === "string" && id.trim()) resolve(id);
        else failed();
      } catch {
        failed();
      }
    };
    xhr.onerror = xhr.onabort = xhr.ontimeout = failed;
    xhr.send(file);
  });
}

interface ArchiveLimits {
  zipLimit?: number | null;
  intakeLimit?: number;
  zipMaxBytes?: number;
}

export function ImportWizard({ zipLimit, intakeLimit = 2000, zipMaxBytes = 15 * 1024 * 1024 }: ArchiveLimits) {
  const t = useTranslations("imports");
  const locale = useLocale();
  const toast = useToast();
  const router = useRouter();
  const fileHintId = useId();
  const [jobId, setJobId] = useState("");
  const [kind, setKind] = useState<"csv" | "zip">("csv");
  const [file, setFile] = useState<File | null>(null);
  const [csvText, setCsvText] = useState("");
  const [preview, setPreview] = useState<Preview | null>(null);
  const [mapping, setMapping] = useState<Record<string, (typeof FIELDS)[number]>>({});
  const [percent, setPercent] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);

  const [reading, setReading] = useState(false);
  const [revision, setRevision] = useState(0);
  const selection = useRef(0);
  const attempt = useRef<{ key: string; upload?: string } | null>(null);
  const mapped = Object.values(mapping).filter((field) => field !== "ignore");
  const unique = new Set(mapped).size === mapped.length;
  const archiveCount = Math.min(zipLimit ?? intakeLimit, intakeLimit);
  const zipBlocked = kind === "zip" && (zipLimit === undefined || archiveCount <= 0);
  const oversized = kind === "zip" && (file?.size ?? 0) > zipMaxBytes;
  const csvReady = preview && preview.total > 0 && unique && mapped.includes("name") && (mapped.includes("email") || mapped.includes("phone"));

  function reset() {
    selection.current += 1;
    attempt.current = null;
    setFile(null);
    setReading(false);
    setCsvText("");
    setPreview(null);
    setMapping({});
    setPercent(null);
    setRevision((value) => value + 1);
  }

  function failure(error: unknown, fallback: "uploadFailed" | "previewFailed" | "startUnknown") {
    const status = error instanceof ApiError ? error.status : 0;
    const hint = status === 401 || status === 403 ? "requestAccess" : status === 413 ? "splitFile" : status === 402 && kind === "zip" ? "zipExcluded" : fallback;
    toast.push({ tone: "error", title: t("failed"), description: t(hint) });
  }

  async function choose(next: File | null) {
    const request = ++selection.current;
    attempt.current = null;
    setFile(next);
    setPreview(null);
    setMapping({});
    setCsvText("");
    setReading(false);
    if (!next || kind !== "csv" || !jobId) return;
    setReading(true);
    try {
      const text = await next.text();
      if (selection.current !== request) return;
      const res = await api<Preview>("/v1/imports", {
        method: "POST",
        body: { job_id: jobId, kind: "csv", csv_text: text, preview: true },
        idempotent: false,
      });
      if (selection.current !== request) return;
      if (res.total === 0 || !res.columns.length) {
        toast.push({ tone: "error", title: t("failed"), description: t("emptyCsv") });
        reset();
        return;
      }
      setCsvText(text);
      setMapping(Object.fromEntries(res.columns.map((c) => [c, guess(c)])));
      setPreview(res);
    } catch (error) {
      if (selection.current === request) {
        failure(error, "previewFailed");
        reset();
      }
    } finally {
      if (selection.current === request) setReading(false);
    }
  }

  async function start() {
    if (busy || !file || !jobId || zipBlocked || oversized || (kind === "csv" && !csvReady)) return;
    setBusy(true);
    const current: { key: string; upload?: string } = attempt.current ?? { key: newIdempotencyKey() };
    attempt.current = current;
    try {
      const headers = { "Idempotency-Key": current.key };
      if (kind === "zip") {
        if (!current.upload) {
          setPercent(0);
          current.upload = await uploadWithProgress(file, setPercent);
        }
        await api("/v1/imports", { method: "POST", headers, body: { job_id: jobId, kind: "zip", file_id: current.upload } });
      } else {
        const columnMap = Object.fromEntries(Object.entries(mapping).filter(([, field]) => field !== "ignore"));
        await api("/v1/imports", { method: "POST", headers, body: { job_id: jobId, kind: "csv", csv_text: csvText, column_map: columnMap } });
      }
      toast.push({ tone: "success", title: t("started") });
      reset();
      router.refresh();
    } catch (error) {
      failure(error, kind === "zip" && !current.upload ? "uploadFailed" : "startUnknown");
    } finally {
      setPercent(null);
      setBusy(false);
    }
  }

  return (
    <fieldset disabled={busy} className="flex min-w-0 flex-col gap-5">
      <div className="flex flex-col gap-1.5 text-sm font-medium">
        <label htmlFor="import-job">{t("job")}</label>
        <JobPicker
          id="import-job"
          label={t("job")}
          placeholder={t("chooseJob")}
          onPick={(job) => {
            setJobId(job?.id ?? "");
            reset();
          }}
          required
        />
      </div>
      <fieldset>
        <legend className="mb-2 text-sm font-medium">{t("kind")}</legend>
        <div className="grid gap-3 sm:grid-cols-2">
          {(["csv", "zip"] as const).map((k) => {
            const Icon = k === "csv" ? FileSpreadsheet : FileArchive;
            return (
              <label key={k} className={cn("flex cursor-pointer gap-3 rounded-xl border p-4 transition-colors", kind === k ? "border-accent bg-accent/5" : "border-line hover:bg-fg/[0.02]")}>
                <input
                  type="radio"
                  name="kind"
                  value={k}
                  checked={kind === k}
                  onChange={() => {
                    setKind(k);
                    reset();
                  }}
                  className="sr-only"
                />
                <Icon className="mt-0.5 size-5 shrink-0 text-accent" strokeWidth={1.75} aria-hidden />
                <span>
                  <span className="block font-bold">{t(k)}</span>
                  <span className="text-sm text-muted">{t(`${k}Hint`)}</span>
                </span>
              </label>
            );
          })}
        </div>
      </fieldset>
      {kind === "zip" && (
        zipBlocked ? (
          <p role="alert" className="text-sm text-danger">{t(zipLimit === undefined ? "zipUnknown" : "zipExcluded")}</p>
        ) : (
          <p role="status" className="text-sm text-muted">
            {t("zipLimits", {
              count: archiveCount,
              plan: zipLimit === null ? t("zipUnlimited") : zipLimit?.toLocaleString(locale) ?? "",
              intake: intakeLimit,
              size: zipMaxBytes / (1024 * 1024),
            })}
          </p>
        )
      )}
      <fieldset disabled={!jobId || zipBlocked} className="min-w-0">
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("file")}
          <FilePicker
            key={revision}
            aria-label={t("file")}
            aria-describedby={jobId ? undefined : fileHintId}
            accept={kind === "csv" ? ".csv,text/csv" : ".zip,application/zip"}
            onPick={(file) => void choose(file)}
          />
        </label>
        {oversized ? <p role="alert" className="mt-1 text-sm text-danger">{t("splitFile")}</p> : null}
        {!jobId ? <p id={fileHintId} className="mt-1 text-sm text-muted">{t("fileNeedsJob")}</p> : null}
        {reading ? <p role="status" className="mt-1 text-sm text-muted">{t("reading")}</p> : null}
      </fieldset>

      {preview ? (
        <section aria-labelledby="mapping" className="flex flex-col gap-3">
          <div>
            <SectionTitle as="h3" id="mapping" className="font-bold">
              {t("mapping")}
            </SectionTitle>
            <p className="text-sm text-muted">{t("mappingHint")}</p>
          </div>
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line bg-surface-2">
                  {preview.columns.map((column) => (
                    <th key={column} scope="col" className="min-w-40 px-3 py-2 text-start align-top">
                      <span className="block truncate font-bold" title={column}>
                        {column}
                      </span>
                      <Select
                        aria-label={`${t("field")}: ${column}`}
                        value={mapping[column] ?? "ignore"}
                        onChange={(e) => {
                          attempt.current = null;
                          const field = e.target.value as (typeof FIELDS)[number];
                          setMapping((m) => ({ ...m, [column]: field }));
                        }}
                        className="mt-1.5 min-h-11 text-sm"
                      >
                        {FIELDS.map((field) => (
                          <option key={field} value={field}>
                            {t(`fields.${field}`)}
                          </option>
                        ))}
                      </Select>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {preview.rows.slice(0, 5).map((row, i) => (
                  <tr key={i}>
                    {preview.columns.map((column) => (
                      <td key={column} className="max-w-48 truncate px-3 py-2" dir="auto">
                        {row[column]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-muted">{t("previewRows", { count: Math.min(5, preview.rows.length), total: preview.total })}</p>
          {!csvReady ? <p className="text-sm text-copper-700 dark:text-copper">{t(unique ? "needName" : "duplicateMapping")}</p> : null}
        </section>
      ) : null}

      {percent !== null ? <Progress value={percent} label={t("uploading", { percent })} /> : null}

      <Button
        variant="primary"
        size="lg"
        className="self-start"
        loading={busy}
        disabled={!file || !jobId || zipBlocked || oversized || (kind === "csv" && !csvReady)}
        onClick={start}
        icon={<Upload className="size-4" strokeWidth={1.75} aria-hidden />}
      >
        {t("start")}
      </Button>
    </fieldset>
  );
}
