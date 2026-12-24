"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { BarList } from "@resana/ui/charts";
import { cn } from "@resana/ui/cn";
import { EmptyState, ErrorState, Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Checkbox, Input, Select } from "@resana/ui/input";
import { formatDate, formatNumber } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery } from "@tanstack/react-query";
import { ChartNoAxesColumn, Download, RotateCcw, Save, Table2, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { ConditionRows } from "@/components/automation/condition-rows";
import { SentenceBox } from "@/components/automation/sentence-box";
import { BANDS, type Condition, type FieldOption, fieldLabel } from "@/components/automation/types";
import { JobChip, JobPicker } from "@/components/job-picker";
import { useSave } from "@/components/settings/use-save";
import { api } from "@/lib/api/browser";
import { toProblem } from "@/lib/api/problem";

const MEASURES = ["applications", "active", "interviewed", "offers", "hires", "rejected", "withdrawn", "interview_rate", "offer_rate", "hire_rate", "days_to_hire", "hours_to_first_review", "days_in_stage", "average_field"] as const;
const PERIODS = [30, 90, 180, 365, 730] as const;

export interface ReportSpec {
  measures: string[];
  group_by: string;
  split_by: string | null;
  filters: Condition[];
  match: "all" | "any";
  job_ids: string[];
  days: number;
  chart: "table" | "bars";
  field: string | null;
}

export interface SavedReport {
  id: string;
  name: string;
  spec: ReportSpec;
  shared: boolean;
  mine: boolean;
  sentence: string | null;
}

export interface ReportOptions {
  groups: string[];
  fields: FieldOption[];
}

interface Named {
  key: string;
  label: { fa: string; en: string } | null;
}

interface Result {
  rows: (Named & { values: Record<string, number | null>; split?: Record<string, number | null>; count: number })[];
  more_rows: number;
  splits: Named[];
  totals: Record<string, number | null>;
  applications: number;
  units: Record<string, "count" | "rate" | "average">;
  counted_twice: boolean;
}

const START: ReportSpec = { measures: ["applications", "interviewed", "hires"], group_by: "job", split_by: null, filters: [], match: "all", job_ids: [], days: 90, chart: "bars", field: null };

export function ReportBuilder({ options, saved: initial }: { options: ReportOptions; saved: SavedReport[] }) {
  const t = useTranslations("reportBuilder");
  const conditions = useTranslations("conditions");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const { busy, run } = useSave();
  const [saved, setSaved] = useState(initial);
  const [current, setCurrent] = useState<SavedReport | null>(null);
  const [spec, setSpec] = useState<ReportSpec>(START);
  const [name, setName] = useState("");
  const [shared, setShared] = useState(false);
  const [sentence, setSentence] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const clean: ReportSpec = { ...spec, filters: spec.filters.filter((c) => c.op === "empty" || c.op === "not_empty" || c.value !== "") };
  const complete = clean.measures.length > 0 && (!clean.measures.includes("average_field") || Boolean(clean.field));
  const query = useQuery({ queryKey: ["report-builder", clean], queryFn: () => api<Result>("/v1/report-builder/run", { body: clean, idempotent: false }), enabled: complete, placeholderData: (old) => old });
  const numbers = options.fields.filter((f) => f.kind === "number");
  const patch = (next: Partial<ReportSpec>) => setSpec((s) => ({ ...s, ...next }));

  const groupName = (key: string) => {
    const own = options.fields.find((f) => f.key === key);
    return own ? fieldLabel(own, locale) : t(`groups.${key}`);
  };
  const measureName = (key: string) => {
    if (key !== "average_field") return t(`measures.${key}`);
    const own = options.fields.find((f) => f.key === spec.field);
    return own ? t("averageOf", { field: fieldLabel(own, locale) }) : t("measures.average_field");
  };
  function rowName(group: string, row: Named): string {
    if (row.label) return row.label[locale];
    if (row.key === "" || row.key === "-" || row.key === "none") return t("none");
    if (group === "week" || group === "month") return formatDate(row.key, locale);
    if (group === "source") return conditions.has(`sources.${row.key}`) ? conditions(`sources.${row.key}`) : row.key;
    if (group === "band") return (BANDS as readonly string[]).includes(row.key) ? conditions(`bands.${row.key}`) : row.key;
    if (group === "status") return t.has(`statuses.${row.key}`) ? t(`statuses.${row.key}`) : row.key;
    if (group.startsWith("custom.") && (row.key === "yes" || row.key === "no")) return common(row.key);
    return row.key;
  }
  function amount(value: number | null | undefined, unit: string | undefined): string {
    if (value === null || value === undefined) return "—";
    if (unit === "rate") return `${formatNumber(Math.round(value * 1000) / 10, locale)}${locale === "fa" ? "٪" : "%"}`;
    return formatNumber(value, locale);
  }

  function open(report: SavedReport) {
    setCurrent(report);
    setSpec(report.spec);
    setName(report.name);
    setShared(report.shared);
    setSentence(report.sentence);
  }

  function reset() {
    setCurrent(null);
    setSpec(START);
    setName("");
    setShared(false);
    setSentence(null);
  }

  async function save() {
    const body = { name: name.trim(), spec: clean, shared, sentence };
    const mine = current?.mine ? current : null;
    const out = await run(() => (mine ? api<SavedReport>(`/v1/saved-reports/${mine.id}`, { method: "PUT", body }) : api<SavedReport>("/v1/saved-reports", { body })), t("saved"));
    if (!out) return;
    setCurrent(out);
    setSaved((all) => [out, ...all.filter((r) => r.id !== out.id)]);
  }

  async function remove(report: SavedReport) {
    const done = await run(async () => {
      await api(`/v1/saved-reports/${report.id}`, { method: "DELETE" });
      return true;
    }, t("deleted"));
    if (!done) return;
    setSaved((all) => all.filter((r) => r.id !== report.id));
    reset();
  }

  async function exportCsv() {
    setExporting(true);
    try {
      const res = await fetch("/api/kadr/v1/report-builder/csv", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(clean), credentials: "same-origin" });
      if (!res.ok) throw new Error((await toProblem(res)).detail ?? undefined);
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "kadr-report.csv";
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      toast.push({ tone: "error", title: t("exportFailed"), description: error instanceof Error ? error.message : undefined });
    } finally {
      setExporting(false);
    }
  }

  const data = query.data;
  const first = spec.measures[0] ?? "applications";
  const unit = data?.units[first];
  const bars = (data?.rows ?? []).slice(0, 20).map((r) => ({ label: rowName(spec.group_by, r), value: unit === "rate" ? Math.round((r.values[first] ?? 0) * 1000) / 10 : (r.values[first] ?? 0) }));

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[20rem_1fr]">
      <div className="flex flex-col gap-6">
        <Card>
          <CardHeader title={t("savedTitle")} />
          {saved.length === 0 ? (
            <p className="px-5 pb-5 text-sm text-muted">{t("noSaved")}</p>
          ) : (
            <ul className="flex flex-col gap-1 px-3 pb-3">
              {saved.map((report) => (
                <li key={report.id}>
                  <button type="button" aria-pressed={current?.id === report.id} onClick={() => open(report)} className={cn("flex w-full items-center justify-between gap-2 rounded-xl px-3 py-2 text-start text-sm hover:bg-fg/5", current?.id === report.id && "bg-fg/5 font-semibold")}>
                    <span className="min-w-0 truncate">{report.name}</span>
                    {report.shared ? <Badge>{report.mine ? t("sharedBadge") : t("fromTeam")}</Badge> : null}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <Card>
          <CardHeader title={t("settings")} />
          <CardBody className="flex flex-col gap-4">
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-2 text-sm font-medium">{t("count")}</legend>
              {MEASURES.filter((m) => m !== "average_field" || numbers.length).map((m) => (
                <Checkbox
                  key={m}
                  label={t(`measures.${m}`)}
                  checked={spec.measures.includes(m)}
                  disabled={!spec.measures.includes(m) && spec.measures.length >= 4 && !spec.split_by}
                  onChange={(e) => {
                    const next = e.target.checked ? (spec.split_by ? [m] : [...spec.measures, m]) : spec.measures.filter((x) => x !== m);
                    patch({ measures: next, field: next.includes("average_field") ? (spec.field ?? numbers[0]?.key ?? null) : null });
                  }}
                />
              ))}
            </fieldset>
            {spec.measures.includes("average_field") ? (
              <Field label={t("averageField")}>
                {(p) => (
                  <Select {...p} value={spec.field ?? ""} onChange={(e) => patch({ field: e.target.value })}>
                    {numbers.map((f) => (
                      <option key={f.key} value={f.key}>
                        {fieldLabel(f, locale)}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
            ) : null}
            <Field label={t("groupBy")}>
              {(p) => (
                <Select {...p} value={spec.group_by} onChange={(e) => patch({ group_by: e.target.value, split_by: spec.split_by === e.target.value ? null : spec.split_by })}>
                  {[...options.groups, ...options.fields.map((f) => f.key)].map((g) => (
                    <option key={g} value={g}>
                      {groupName(g)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("splitBy")} hint={t("splitHint")}>
              {(p) => (
                <Select {...p} value={spec.split_by ?? ""} onChange={(e) => patch({ split_by: e.target.value || null, ...(e.target.value ? { measures: spec.measures.slice(0, 1) } : {}) })}>
                  <option value="">{t("noSplit")}</option>
                  {[...options.groups, ...options.fields.map((f) => f.key)]
                    .filter((g) => g !== spec.group_by)
                    .map((g) => (
                      <option key={g} value={g}>
                        {groupName(g)}
                      </option>
                    ))}
                </Select>
              )}
            </Field>
            <Field label={t("period")}>
              {(p) => (
                <Select {...p} value={String(spec.days)} onChange={(e) => patch({ days: Number(e.target.value) })}>
                  {[...new Set([...PERIODS, spec.days])]
                    .sort((a, b) => a - b)
                    .map((d) => (
                      <option key={d} value={d}>
                        {t("days", { count: d })}
                      </option>
                    ))}
                </Select>
              )}
            </Field>
            <Field label={t("jobs")}>
              {(p) => (
                <div className="flex flex-col gap-2">
                  <JobPicker
                    {...p}
                    label={t("jobs")}
                    placeholder={spec.job_ids.length ? t("manyJobs", { count: spec.job_ids.length }) : t("allJobs")}
                    status="all"
                    keep={false}
                    onPick={(job) => job && !spec.job_ids.includes(job.id) && patch({ job_ids: [...spec.job_ids, job.id] })}
                  />
                  {spec.job_ids.length ? (
                    <div className="flex flex-wrap gap-1.5">
                      {spec.job_ids.map((id) => (
                        <JobChip key={id} id={id} onRemove={() => patch({ job_ids: spec.job_ids.filter((j) => j !== id) })} />
                      ))}
                    </div>
                  ) : null}
                </div>
              )}
            </Field>
            <fieldset>
              <legend className="mb-2 text-sm font-medium">{t("filters")}</legend>
              <ConditionRows conditions={spec.filters} match={spec.match} fields={options.fields} onChange={({ conditions: filters, match }) => patch({ filters, match })} />
            </fieldset>
          </CardBody>
        </Card>
      </div>
      <div className="flex min-w-0 flex-col gap-6">
        <SentenceBox<{ available: boolean; spec: ReportSpec | null; name: string; problems: string[]; left_out: string[] }>
          path="/v1/report-builder/write"
          label={t("sentence")}
          placeholder={t("sentenceHint")}
          examples={[t("examples.source"), t("examples.speed")]}
          onWritten={(out, text) => {
            if (!out.spec) return;
            setCurrent(null);
            setSpec(out.spec);
            setName(out.name);
            setSentence(text);
          }}
        />
        <Card>
          <CardHeader
            title={name || t("result")}
            description={data ? t("based", { count: data.applications }) : undefined}
            icon={<ChartNoAxesColumn className="size-5" strokeWidth={1.75} aria-hidden />}
            action={
              <div className="flex gap-2">
                <Button size="sm" variant="ghost" aria-pressed={spec.chart === "table"} onClick={() => patch({ chart: spec.chart === "table" ? "bars" : "table" })} icon={<Table2 className="size-4" aria-hidden />}>
                  {spec.chart === "table" ? t("withBars") : t("onlyTable")}
                </Button>
                <Button size="sm" variant="outline" loading={exporting} disabled={!data?.rows.length} onClick={exportCsv} icon={<Download className="size-4" aria-hidden />}>
                  CSV
                </Button>
              </div>
            }
          />
          <CardBody>
            {!complete ? (
              <EmptyState title={t("chooseMeasure")} />
            ) : query.isLoading ? (
              <Skeleton className="h-64" />
            ) : query.error ? (
              <ErrorState title={t("failed")} description={query.error.message} action={<Button onClick={() => query.refetch()}><RotateCcw aria-hidden />{common("retry")}</Button>} />
            ) : !data?.rows.length ? (
              <EmptyState title={t("empty")} description={t("emptyHint")} />
            ) : (
              <div className="flex flex-col gap-6" aria-busy={query.isFetching}>
                {spec.chart === "bars" && !spec.split_by ? <BarList data={bars} locale={locale} valueSuffix={unit === "rate" ? (locale === "fa" ? "٪" : "%") : ""} /> : null}
                <div className="overflow-x-auto">
                  <table className="w-full min-w-md text-sm">
                    <thead>
                      <tr className="border-b border-line text-muted">
                        <th scope="col" className="py-2 pe-4 text-start font-medium">
                          {groupName(spec.group_by)}
                        </th>
                        {(spec.split_by ? data.splits.map((s) => ({ key: s.key, label: rowName(spec.split_by ?? "", s) })) : spec.measures.map((m) => ({ key: m, label: measureName(m) }))).map((c) => (
                          <th key={c.key} scope="col" className="px-3 py-2 text-end font-medium">
                            {c.label}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {data.rows.map((row) => (
                        <tr key={row.key}>
                          <th scope="row" className="py-2.5 pe-4 text-start font-medium">
                            {rowName(spec.group_by, row)}
                          </th>
                          {spec.split_by
                            ? data.splits.map((s) => (
                                <td key={s.key} className="px-3 py-2.5 text-end tabular-nums">
                                  {amount(row.split?.[s.key], unit)}
                                </td>
                              ))
                            : spec.measures.map((m) => (
                                <td key={m} className="px-3 py-2.5 text-end tabular-nums">
                                  {amount(row.values[m], data.units[m])}
                                </td>
                              ))}
                        </tr>
                      ))}
                    </tbody>
                    {spec.split_by ? null : (
                      <tfoot>
                        <tr className="border-t border-line font-semibold">
                          <th scope="row" className="py-2.5 pe-4 text-start">
                            {t("total")}
                          </th>
                          {spec.measures.map((m) => (
                            <td key={m} className="px-3 py-2.5 text-end tabular-nums">
                              {amount(data.totals[m], data.units[m])}
                            </td>
                          ))}
                        </tr>
                      </tfoot>
                    )}
                  </table>
                </div>
                {data.more_rows ? <p className="text-xs text-muted">{t("more", { count: data.more_rows })}</p> : null}
                {data.counted_twice ? <p className="text-xs text-muted">{t("twice")}</p> : null}
              </div>
            )}
          </CardBody>
          <div className="flex flex-wrap items-center gap-3 border-t border-line px-5 py-4">
            <Input aria-label={t("name")} placeholder={t("name")} value={name} maxLength={200} onChange={(e) => setName(e.target.value)} className="min-w-48 flex-1" />
            <Checkbox label={t("share")} checked={shared} onChange={(e) => setShared(e.target.checked)} />
            <Button variant="primary" loading={busy} disabled={!name.trim() || !complete} onClick={save} icon={<Save className="size-4" aria-hidden />}>
              {current?.mine ? common("save") : t("saveNew")}
            </Button>
            {current?.mine ? <Button variant="ghost" aria-label={t("delete")} onClick={() => void remove(current)} icon={<Trash2 className="size-4" aria-hidden />} /> : null}
            {current ? (
              <Button variant="ghost" onClick={reset}><RotateCcw aria-hidden />
                {t("startOver")}
              </Button>
            ) : null}
          </div>
        </Card>
      </div>
    </div>
  );
}
