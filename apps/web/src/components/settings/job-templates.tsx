"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { Dialog } from "@resana/ui/dialog";
import { EmptyState } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Select, Textarea } from "@resana/ui/input";
import { BriefcaseBusiness, Pencil, Plus, Trash2, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useSave } from "./use-save";

export interface JobTemplate {
  id: string | null;
  name: string;
  title: string;
  description_fa: string;
  description_en: string | null;
  criteria: { text: string; kind: "must" | "nice"; weight: number }[];
  knockouts: unknown[];
  employment_type: string;
  remote_type: string;
  default_team: { user_id: string; role_in_job: string }[];
}

const EMPLOYMENT = ["full_time", "part_time", "contract", "internship"] as const;
const REMOTE = ["onsite", "hybrid", "remote"] as const;

const BLANK: JobTemplate = {
  id: null,
  name: "",
  title: "",
  description_fa: "",
  description_en: "",
  criteria: [{ text: "", kind: "must", weight: 2 }],
  knockouts: [],
  employment_type: "full_time",
  remote_type: "onsite",
  default_team: [],
};

function Editor({ initial, onClose }: { initial: JobTemplate; onClose: () => void }) {
  const t = useTranslations("settings.jobTemplates");
  const jobs = useTranslations("jobs");
  const common = useTranslations("common");
  const router = useRouter();
  const { busy, run } = useSave();
  const [draft, setDraft] = useState<JobTemplate>(initial);
  const criteria = draft.criteria.filter((c) => c.text.trim().length >= 2);
  const valid = draft.name.trim().length >= 2 && draft.title.trim().length >= 2;

  async function save() {
    const body = { ...draft, name: draft.name.trim(), title: draft.title.trim(), criteria };
    const ok = await run(() => (draft.id ? api(`/v1/job-templates/${draft.id}`, { method: "PATCH", body }) : api("/v1/job-templates", { body })), t("saved"));
    if (ok) {
      onClose();
      router.refresh();
    }
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title={draft.id ? t("edit") : t("new")}
      description={t("hint")}
      size="lg"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}><X aria-hidden />
            {common("cancel")}
          </Button>
          <Button variant="primary" loading={busy} disabled={!valid} onClick={save}>
            {common("save")}
          </Button>
        </>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("name")} hint={t("nameHint")} required>
          {(p) => <Input {...p} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />}
        </Field>
        <Field label={t("title")} required>
          {(p) => <Input {...p} value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />}
        </Field>
        <Field label={t("employment")}>
          {(p) => (
            <Select {...p} value={draft.employment_type} onChange={(e) => setDraft({ ...draft, employment_type: e.target.value })}>
              {EMPLOYMENT.map((v) => (
                <option key={v} value={v}>
                  {jobs(`employment.${v}`)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label={t("remote")}>
          {(p) => (
            <Select {...p} value={draft.remote_type} onChange={(e) => setDraft({ ...draft, remote_type: e.target.value })}>
              {REMOTE.map((v) => (
                <option key={v} value={v}>
                  {jobs(`remote.${v}`)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label={t("descriptionEn")} className="sm:col-span-2">
          {(p) => <Textarea {...p} rows={5} dir="ltr" value={draft.description_en ?? ""} onChange={(e) => setDraft({ ...draft, description_en: e.target.value })} />}
        </Field>
        <Field label={t("descriptionFa")} className="sm:col-span-2">
          {(p) => <Textarea {...p} rows={4} dir="rtl" value={draft.description_fa} onChange={(e) => setDraft({ ...draft, description_fa: e.target.value })} />}
        </Field>
        <fieldset className="flex flex-col gap-2 sm:col-span-2">
          <legend className="mb-1 text-sm font-medium">{t("criteria")}</legend>
          {draft.criteria.map((c, i) => (
            <div key={i} className="flex items-center gap-2">
              <Input
                aria-label={t("criterionN", { n: i + 1 })}
                value={c.text}
                placeholder={t("criterionPlaceholder")}
                onChange={(e) => setDraft({ ...draft, criteria: draft.criteria.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)) })}
              />
              <Select
                aria-label={t("kind")}
                value={c.kind}
                onChange={(e) => setDraft({ ...draft, criteria: draft.criteria.map((x, j) => (j === i ? { ...x, kind: e.target.value as "must" | "nice" } : x)) })}
                className="w-32"
              >
                <option value="must">{t("must")}</option>
                <option value="nice">{t("nice")}</option>
              </Select>
              <Button size="sm" variant="ghost" aria-label={t("removeCriterion")} onClick={() => setDraft({ ...draft, criteria: draft.criteria.filter((_, j) => j !== i) })} icon={<Trash2 className="size-4" aria-hidden />} />
            </div>
          ))}
          <Button
            size="sm"
            variant="soft"
            className="self-start"
            disabled={draft.criteria.length >= 15}
            onClick={() => setDraft({ ...draft, criteria: [...draft.criteria, { text: "", kind: "nice", weight: 2 }] })}
            icon={<Plus className="size-4" aria-hidden />}
          >
            {t("addCriterion")}
          </Button>
        </fieldset>
      </div>
    </Dialog>
  );
}

export function JobTemplatesSettings({ templates }: { templates: JobTemplate[] }) {
  const t = useTranslations("settings.jobTemplates");
  const jobs = useTranslations("jobs");
  const router = useRouter();
  const { run } = useSave();
  const [editing, setEditing] = useState<JobTemplate | null>(null);

  async function remove(template: JobTemplate) {
    const done = await run(async () => {
      await api(`/v1/job-templates/${template.id}`, { method: "DELETE" });
      return true;
    }, t("deleted"));
    if (done) router.refresh();
  }

  return (
    <Card>
      <CardHeader
        title={t("heading")}
        description={t("description")}
        icon={<BriefcaseBusiness className="size-5" strokeWidth={1.75} aria-hidden />}
        action={
          <Button size="sm" variant="primary" onClick={() => setEditing(BLANK)} icon={<Plus className="size-4" aria-hidden />}>
            {t("new")}
          </Button>
        }
      />
      {templates.length === 0 ? (
        <EmptyState art="document" title={t("empty")} description={t("emptyHint")} className="py-12" />
      ) : (
        <ul className="divide-y divide-line">
          {templates.map((tpl) => (
            <li key={tpl.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
              <div className="min-w-0 flex-1">
                <p className="truncate font-bold">{tpl.name}</p>
                <p className="mt-0.5 text-sm text-muted">
                  {tpl.title} · {jobs(`remote.${tpl.remote_type}`)} · {jobs(`employment.${tpl.employment_type}`)}
                </p>
              </div>
              <Badge tone="violet">{t("criteriaCount", { count: tpl.criteria.length })}</Badge>
              <span className="flex gap-1">
                <Button size="sm" variant="ghost" aria-label={t("editNamed", { name: tpl.name })} onClick={() => setEditing({ ...BLANK, ...tpl })} icon={<Pencil className="size-4" aria-hidden />} />
                <Button size="sm" variant="ghost" aria-label={t("deleteNamed", { name: tpl.name })} className="text-danger-700 dark:text-red-copper" onClick={() => void remove(tpl)} icon={<Trash2 className="size-4" aria-hidden />} />
              </span>
            </li>
          ))}
        </ul>
      )}
      {editing ? <Editor initial={editing} onClose={() => setEditing(null)} /> : null}
    </Card>
  );
}
