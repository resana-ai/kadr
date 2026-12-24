"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Dialog } from "@resana/ui/dialog";
import { EmptyState } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Checkbox, Input, Select, Textarea } from "@resana/ui/input";
import { ListPlus, Pencil, Plus, Trash2, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { SentenceBox } from "@/components/automation/sentence-box";
import { useSave } from "@/components/settings/use-save";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { type CustomField, type FieldDraft, KINDS } from "./types";

const EMPTY: FieldDraft = { label: "", label_en: null, kind: "text", options: [], hint: null, from_resume: false, active: true };

function valid(field: FieldDraft): boolean {
  return field.label.trim().length > 0 && (field.kind !== "choice" || field.options.filter((o) => o.trim()).length >= 2);
}

function FieldForm({ draft, onChange }: { draft: FieldDraft; onChange: (next: FieldDraft) => void }) {
  const t = useTranslations("customFields");
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Field label={t("label")} required>
        {(p) => <Input {...p} dir="auto" value={draft.label} maxLength={80} onChange={(e) => onChange({ ...draft, label: e.target.value })} />}
      </Field>
      <Field label={t("labelEn")}>{(p) => <Input {...p} dir="ltr" value={draft.label_en ?? ""} maxLength={80} onChange={(e) => onChange({ ...draft, label_en: e.target.value || null })} />}</Field>
      <Field label={t("kind")}>
        {(p) => (
          <Select {...p} value={draft.kind} onChange={(e) => onChange({ ...draft, kind: e.target.value as FieldDraft["kind"] })}>
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {t(`kinds.${k}`)}
              </option>
            ))}
          </Select>
        )}
      </Field>
      <Field label={t("hint")} hint={t("hintHint")}>
        {(p) => <Input {...p} dir="auto" value={draft.hint ?? ""} maxLength={300} onChange={(e) => onChange({ ...draft, hint: e.target.value || null })} />}
      </Field>
      {draft.kind === "choice" ? (
        <Field label={t("options")} hint={t("optionsHint")} className="sm:col-span-2">
          {(p) => <Textarea {...p} dir="auto" value={draft.options.join("\n")} onChange={(e) => onChange({ ...draft, options: e.target.value.split("\n") })} />}
        </Field>
      ) : null}
      <Checkbox className="sm:col-span-2" checked={draft.from_resume} onChange={(e) => onChange({ ...draft, from_resume: e.target.checked })} label={t("fromResume")} />
    </div>
  );
}

export function FieldsManager({ fields, jobId, canEdit }: { fields: CustomField[]; jobId: string | null; canEdit: boolean }) {
  const t = useTranslations("customFields");
  const common = useTranslations("common");
  const locale = useLocale();
  const router = useRouter();
  const { busy, run } = useSave();
  const [editing, setEditing] = useState<string | null>(null);
  const [drafts, setDrafts] = useState<FieldDraft[]>([]);

  function open(field: CustomField | null) {
    setEditing(field?.id ?? "new");
    setDrafts([field ? { label: field.label, label_en: field.label_en, kind: field.kind, options: field.options, hint: field.hint, from_resume: field.from_resume, active: field.active } : EMPTY]);
  }

  const body = (draft: FieldDraft) => ({ ...draft, options: draft.kind === "choice" ? draft.options.map((o) => o.trim()).filter(Boolean) : [], job_id: jobId });

  async function save() {
    const done = await run(async () => {
      if (editing === "new") for (const draft of drafts) await api("/v1/custom-fields", { body: body(draft) });
      else if (drafts[0]) await api(`/v1/custom-fields/${editing}`, { method: "PATCH", body: body(drafts[0]) });
      return true;
    });
    router.refresh();
    if (done) setEditing(null);
  }

  async function setActive(field: CustomField, active: boolean) {
    const { label, label_en, kind, options, hint, from_resume } = field;
    const done = await run(() => api(`/v1/custom-fields/${field.id}`, { method: "PATCH", body: { label, label_en, kind, options, hint, from_resume, active, job_id: field.job_id } }));
    if (done) router.refresh();
  }

  return (
    <Card>
      <CardHeader
        title={t("title")}
        description={jobId ? t("descriptionJob") : t("description")}
        icon={<ListPlus className="size-5" strokeWidth={1.75} aria-hidden />}
        action={
          canEdit ? (
            <Button size="sm" variant="primary" onClick={() => open(null)} icon={<Plus className="size-4" aria-hidden />}>
              {t("new")}
            </Button>
          ) : null
        }
      />
      {fields.length === 0 ? (
        <EmptyState title={t("empty")} description={t("emptyHint")} />
      ) : (
        <ul className="divide-y divide-line">
          {fields.map((field) => (
            <li key={field.id} className={cn("flex flex-wrap items-center gap-3 px-5 py-4", !field.active && "opacity-60")}>
              <div className="min-w-0 flex-1 basis-56">
                <p className="font-semibold">
                  {locale === "fa" ? field.label : (field.label_en ?? field.label)}
                  {jobId && !field.job_id ? <Badge className="ms-2">{t("company")}</Badge> : null}
                  {field.from_resume ? <Badge className="ms-2">{t("read")}</Badge> : null}
                </p>
                <p className="mt-1 text-sm text-muted">
                  {t(`kinds.${field.kind}`)}
                  {field.options.length ? ` · ${field.options.join(locale === "fa" ? "، " : ", ")}` : ""}
                </p>
              </div>
              {canEdit && field.job_id === jobId ? (
                <>
                  <Button size="sm" variant="ghost" aria-label={t("edit")} onClick={() => open(field)} icon={<Pencil className="size-4" aria-hidden />} />
                  <Button size="sm" variant="outline" disabled={busy} onClick={() => void setActive(field, !field.active)}>
                    {field.active ? t("hide") : t("show")}
                  </Button>
                </>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {editing ? (
        <Dialog
          open
          size="lg"
          onClose={() => setEditing(null)}
          closeLabel={common("close")}
          title={editing === "new" ? t("new") : t("edit")}
          footer={
            <>
              <Button variant="ghost" onClick={() => setEditing(null)}><X aria-hidden />
                {common("cancel")}
              </Button>
              <Button variant="primary" loading={busy} disabled={!drafts.length || !drafts.every(valid)} onClick={save}>
                {drafts.length > 1 ? t("saveMany", { count: drafts.length }) : common("save")}
              </Button>
            </>
          }
        >
          <div className="flex flex-col gap-5">
            {editing === "new" ? (
              <SentenceBox<{ available: boolean; fields: FieldDraft[] }>
                path="/v1/custom-fields/write"
                jobId={jobId}
                label={t("sentence")}
                placeholder={t("sentenceHint")}
                examples={[t("example")]}
                onWritten={(out) => {
                  if (out.fields.length) setDrafts(out.fields.map((f) => ({ ...EMPTY, ...f, active: true })));
                }}
              />
            ) : null}
            {drafts.map((draft, index) => (
              <div key={index} className={cn(drafts.length > 1 && "rounded-card border border-line p-4")}>
                {drafts.length > 1 ? (
                  <Button size="sm" variant="ghost" className="mb-2" onClick={() => setDrafts(drafts.filter((_, i) => i !== index))} icon={<Trash2 className="size-4" aria-hidden />}>
                    {t("drop")}
                  </Button>
                ) : null}
                <FieldForm draft={draft} onChange={(next) => setDrafts(drafts.map((d, i) => (i === index ? next : d)))} />
              </div>
            ))}
          </div>
        </Dialog>
      ) : null}
    </Card>
  );
}
