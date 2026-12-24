"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Input, Textarea } from "@resana/ui/input";
import { Mail, MessageSquare, Pencil, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { Refine } from "@/components/refine";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useSave } from "./use-save";

export interface Template {
  id: string;
  kind: string;
  channel: "email" | "sms";
  locale: "en" | "fa";
  name: string;
  subject: string | null;
  body: string;
  scope: "org" | "personal";
  is_default: boolean;
  active: boolean;
  variables: string[];
}

const TEMPLATE_KINDS = [
  "ack", "portal_link", "reviewing", "invite", "reminder",
  "reject", "offer", "still_reviewing", "withdrawn", "review_result",
] as const;

const PLACEHOLDERS = ["candidate.first_name", "job.title", "org.name", "portal.url"];

function Editor({ template, onDone }: { template: Template; onDone: () => void }) {
  const t = useTranslations("settings.templates");
  const s = useTranslations("settings");
  const [subject, setSubject] = useState(template.subject ?? "");
  const [body, setBody] = useState(template.body);
  const { busy, run } = useSave();
  const router = useRouter();

  async function save() {
    const ok = await run(() =>
      api(`/v1/message-templates/${template.id}`, {
        method: "PATCH",
        body: { kind: template.kind, channel: template.channel, locale: template.locale, name: template.name, subject: template.channel === "email" ? subject : null, body, scope: template.scope, active: template.active },
      }),
    );
    if (ok !== null) {
      onDone();
      router.refresh();
    }
  }

  return (
    <div className="flex flex-col gap-3" dir={template.locale === "fa" ? "rtl" : "ltr"}>
      {template.channel === "email" ? (
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("subject")}
          <Input value={subject} onChange={(e) => setSubject(e.target.value)} />
        </label>
      ) : null}
      <label className="flex flex-col gap-1.5 text-sm font-medium">
        {t("body")}
        <Textarea value={body} rows={template.channel === "sms" ? 3 : 8} maxLength={5000} onChange={(e) => setBody(e.target.value)} />
      </label>
      <Refine
        maxLength={5000}
        surface="message_template"
        field="Message template sent to applicants"
        facts={{ kind: template.kind, channel: template.channel }}
        actions={["clearer", "shorten", "friendly", "formal", "fix"]}
        value={body}
        onChange={setBody}
      />
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onDone}><X aria-hidden />
          {t("cancel")}
        </Button>
        <Button variant="primary" loading={busy} disabled={body.trim().length < 2} onClick={save}>
          {s("save")}
        </Button>
      </div>
    </div>
  );
}

export function TemplatesSettings({ templates }: { templates: Template[] }) {
  const t = useTranslations("settings.templates");
  const s = useTranslations("settings");
  const channel = useTranslations("messages.channel");
  const title = (kind: string) => {
    const builtIn = TEMPLATE_KINDS.find((value) => value === kind);
    return builtIn ? t(`kinds.${builtIn}`) : kind.replace(/_/g, " ");
  };
  const [editing, setEditing] = useState<string | null>(null);
  const groups = new Map<string, Template[]>();
  for (const tpl of templates) groups.set(tpl.kind, [...(groups.get(tpl.kind) ?? []), tpl]);
  return (
    <Card>
      <CardHeader
        title={s("sections.templates")}
        description={
          <span className="flex flex-wrap items-center gap-1.5">
            {t("hint")}
            {PLACEHOLDERS.map((p) => (
              <code key={p} dir="ltr" className="rounded-md bg-fg/5 px-1.5 py-0.5 font-mono text-xs">{`{{${p}}}`}</code>
            ))}
          </span>
        }
      />
      <CardBody className="flex flex-col gap-6">
        {[...groups.entries()].map(([kind, items]) => (
          <section key={kind} aria-label={title(kind)}>
            <h3 className="mb-2 text-sm font-bold text-muted [overflow-wrap:anywhere]">{title(kind)}</h3>
            <ul className="flex flex-col gap-2">
              {items.map((tpl) => (
                <li key={tpl.id} className="rounded-xl border border-line p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    {tpl.channel === "email" ? <Mail className="size-4 text-muted" strokeWidth={1.75} aria-hidden /> : <MessageSquare className="size-4 text-muted" strokeWidth={1.75} aria-hidden />}
                    <span className="font-medium">{channel(tpl.channel)}</span>
                    <Badge tone="neutral">{tpl.locale === "fa" ? "فارسی" : "English"}</Badge>
                    {tpl.is_default ? <Badge tone="sky">{t("default")}</Badge> : <Badge tone="violet">{tpl.scope === "org" ? t("org") : t("personal")}</Badge>}
                    {editing !== tpl.id ? (
                      <Button variant="ghost" size="sm" className="ms-auto min-h-11" aria-label={`${t("edit")} · ${title(kind)} · ${channel(tpl.channel)} · ${tpl.locale === "fa" ? "فارسی" : "English"}`} onClick={() => setEditing(tpl.id)}><Pencil aria-hidden />
                        {t("edit")}
                      </Button>
                    ) : null}
                  </div>
                  {editing === tpl.id ? (
                    <div className="mt-3">
                      <Editor template={tpl} onDone={() => setEditing(null)} />
                    </div>
                  ) : (
                    <div className="mt-2 text-sm text-muted [overflow-wrap:anywhere]" dir={tpl.locale === "fa" ? "rtl" : "ltr"}>
                      {tpl.subject ? <p className="font-medium text-fg">{tpl.subject}</p> : null}
                      <p className="line-clamp-2 whitespace-pre-line">{tpl.body}</p>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </section>
        ))}
      </CardBody>
    </Card>
  );
}
