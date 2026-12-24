"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { Dialog } from "@resana/ui/dialog";
import { EmptyState } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Select, Switch, Textarea } from "@resana/ui/input";
import { FileSignature, Pencil, Plus, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useSave } from "./use-save";

export interface OfferTemplate {
  id: string | null;
  name: string;
  locale: "en" | "fa";
  body_html: string;
  requires_approval: boolean;
  version?: number;
}

const PLACEHOLDERS = ["candidate.name", "job.title", "offer.salary", "offer.start_date", "org.name"];

const BLANK: OfferTemplate = {
  id: null,
  name: "",
  locale: "en",
  body_html: "<p>Dear {{ candidate.name }},</p>\n<p>We are delighted to offer you the position of {{ job.title }} at {{ org.name }}.</p>",
  requires_approval: true,
};

function Editor({ initial, onClose }: { initial: OfferTemplate; onClose: () => void }) {
  const t = useTranslations("settings.offerTemplates");
  const common = useTranslations("common");
  const router = useRouter();
  const { busy, run } = useSave();
  const [draft, setDraft] = useState(initial);
  const valid = draft.name.trim().length >= 2 && draft.body_html.trim().length >= 20;

  async function save() {
    const body = { name: draft.name.trim(), locale: draft.locale, body_html: draft.body_html, requires_approval: draft.requires_approval };
    const ok = await run(() => (draft.id ? api(`/v1/offer-templates/${draft.id}`, { method: "PATCH", body }) : api("/v1/offer-templates", { body })), t("saved"));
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
      <div className="grid gap-4 sm:grid-cols-[1fr_10rem]">
        <Field label={t("name")} required>
          {(p) => <Input {...p} value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} />}
        </Field>
        <Field label={t("language")}>
          {(p) => (
            <Select {...p} value={draft.locale} onChange={(e) => setDraft({ ...draft, locale: e.target.value as "en" | "fa" })}>
              <option value="en">English</option>
              <option value="fa">فارسی</option>
            </Select>
          )}
        </Field>
        <Field label={t("body")} hint={t("bodyHint")} className="sm:col-span-2">
          {(p) => (
            <Textarea {...p} rows={10} className="font-mono text-xs" dir={draft.locale === "fa" ? "rtl" : "ltr"} value={draft.body_html} onChange={(e) => setDraft({ ...draft, body_html: e.target.value })} />
          )}
        </Field>
        <div className="flex flex-wrap gap-1.5 sm:col-span-2">
          {PLACEHOLDERS.map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => setDraft({ ...draft, body_html: `${draft.body_html}{{ ${name} }}` })}
              className="rounded-full bg-accent/10 px-2.5 py-1 font-mono text-[0.6875rem] text-accent hover:bg-accent/15"
            >
              {`{{ ${name} }}`}
            </button>
          ))}
        </div>
        <label className="flex items-start justify-between gap-4 rounded-xl border border-line p-3 text-sm sm:col-span-2">
          <span>
            <span className="block font-semibold">{t("approval")}</span>
            <span className="mt-0.5 block text-xs text-muted">{t("approvalHint")}</span>
          </span>
          <Switch checked={draft.requires_approval} onChange={(on) => setDraft({ ...draft, requires_approval: on })} label={t("approval")} />
        </label>
      </div>
    </Dialog>
  );
}

export function OfferTemplatesSettings({ templates, canEdit }: { templates: OfferTemplate[]; canEdit: boolean }) {
  const t = useTranslations("settings.offerTemplates");
  const [editing, setEditing] = useState<OfferTemplate | null>(null);
  return (
    <Card>
      <CardHeader
        title={t("heading")}
        description={t("description")}
        icon={<FileSignature className="size-5" strokeWidth={1.75} aria-hidden />}
        action={
          canEdit ? (
            <Button size="sm" variant="primary" onClick={() => setEditing(BLANK)} icon={<Plus className="size-4" aria-hidden />}>
              {t("new")}
            </Button>
          ) : null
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
                <p className="mt-0.5 line-clamp-1 text-sm text-muted">{tpl.body_html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim()}</p>
              </div>
              <Badge tone="neutral">{tpl.locale === "fa" ? "فارسی" : "English"}</Badge>
              {tpl.requires_approval ? <Badge tone="violet">{t("needsApproval")}</Badge> : null}
              {tpl.version ? <span className="text-xs text-muted">{t("version", { version: tpl.version })}</span> : null}
              {canEdit ? <Button size="sm" variant="ghost" aria-label={t("editNamed", { name: tpl.name })} onClick={() => setEditing(tpl)} icon={<Pencil className="size-4" aria-hidden />} /> : null}
            </li>
          ))}
        </ul>
      )}
      {editing ? <Editor initial={editing} onClose={() => setEditing(null)} /> : null}
    </Card>
  );
}
