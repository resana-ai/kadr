"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { Dialog } from "@resana/ui/dialog";
import { EmptyState } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { formatDate, formatNumber, relativeTime } from "@resana/ui/jalali";
import { Quote, RefreshCw, Send, UserRoundSearch, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useSave } from "@/components/settings/use-save";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";

interface Reason {
  criterion: string;
  kind: "must" | "nice";
  quote: string | null;
  page: number | null;
}

interface EarlierPerson {
  id: string;
  candidate_id: string;
  name: string;
  headline: string | null;
  city: string | null;
  earlier_job: string;
  earlier_job_en: string | null;
  applied_at: string;
  agreed_until: string;
  matched: number;
  total: number;
  reasons: Reason[];
  read_with: string | null;
  status: "found" | "invited";
  decided_at: string | null;
}

export interface EarlierList {
  items: EarlierPerson[];
  checked_at: string | null;
  criteria_ready: boolean;
}

export function EarlierApplicants({ jobId, open, initial }: { jobId: string; open: boolean; initial: EarlierList }) {
  const t = useTranslations("earlier");
  const locale = useLocale() as "fa" | "en";
  const { busy, run } = useSave();
  const [items, setItems] = useState(initial.items);
  const [checked, setChecked] = useState(initial.checked_at);
  const [draft, setDraft] = useState<{ person: EarlierPerson; subject: string; body: string; locale: string } | null>(null);
  const path = `/v1/jobs/${jobId}/earlier-applicants`;

  async function find() {
    const res = await run(() => api<{ items: EarlierPerson[]; checked_at: string; looked_at: number }>(`${path}/find`, { method: "POST", body: {} }), t("looked"));
    if (!res) return;
    setItems(res.items);
    setChecked(res.checked_at);
  }

  async function write(person: EarlierPerson) {
    const res = await run(() => api<{ subject: string; body: string; locale: string }>(`${path}/${person.id}/draft`), t("draftReady"));
    if (res) setDraft({ person, ...res });
  }

  async function send() {
    if (!draft) return;
    const { person, subject, body } = draft;
    const res = await run(() => api<{ decided_at: string }>(`${path}/${person.id}/invite`, { method: "POST", body: { subject, body } }), t("sent"));
    if (!res) return;
    setItems((all) => all.map((i) => (i.id === person.id ? { ...i, status: "invited", decided_at: res.decided_at } : i)));
    setDraft(null);
  }

  async function dismiss(person: EarlierPerson) {
    const done = await run(async () => {
      await api(`${path}/${person.id}/dismiss`, { method: "POST", body: {} });
      return true;
    }, t("dismissed"));
    if (done) setItems((all) => all.filter((i) => i.id !== person.id));
  }

  return (
    <Card>
      <CardHeader
        title={t("title")}
        description={t("description")}
        icon={<UserRoundSearch className="size-5" strokeWidth={1.75} aria-hidden />}
        action={
          <Button variant="outline" size="sm" loading={busy && !draft} disabled={!initial.criteria_ready || busy} onClick={() => void find()} icon={<RefreshCw className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("find")}
          </Button>
        }
      />
      <p className="border-b border-line px-5 pb-4 text-sm text-muted">{checked ? t("checked", { when: relativeTime(checked, locale) }) : t(initial.criteria_ready ? "notChecked" : "noCriteria")}</p>
      {items.length === 0 ? (
        <EmptyState title={t(checked ? "empty" : "emptyBefore")} description={t("emptyHint")} />
      ) : (
        <ul className="divide-y divide-line">
          {items.map((person) => (
            <li key={person.id} className="flex flex-col gap-3 px-5 py-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2">
                    <Link href={`/candidates/${person.candidate_id}`} className="text-base font-bold hover:underline">
                      {person.name}
                    </Link>
                    <Badge tone="neutral">{t("matched", { matched: formatNumber(person.matched, locale), total: formatNumber(person.total, locale) })}</Badge>
                    {person.status === "invited" ? <Badge tone="success">{t("invited")}</Badge> : null}
                  </p>
                  <p className="mt-1 text-sm text-muted">
                    {[person.headline, person.city].filter(Boolean).join(" · ")}
                    {person.headline || person.city ? " · " : ""}
                    {t("before", { job: (locale === "en" ? person.earlier_job_en : null) ?? person.earlier_job, date: formatDate(person.applied_at, locale) })}
                  </p>
                  <p className="mt-0.5 text-xs text-muted">{t("agreed", { date: formatDate(person.agreed_until, locale) })}</p>
                </div>
                {person.status === "found" ? (
                  <div className="flex gap-2">
                    <Button size="sm" variant="primary" disabled={busy || !open} title={open ? undefined : t("notOpen")} onClick={() => void write(person)} icon={<Send className="size-4" strokeWidth={1.75} aria-hidden />}>
                      {t("invite")}
                    </Button>
                    <Button size="sm" variant="ghost" disabled={busy} onClick={() => void dismiss(person)} icon={<X className="size-4" aria-hidden />}>
                      {t("dismiss")}
                    </Button>
                  </div>
                ) : null}
              </div>
              <ul className="grid gap-2 md:grid-cols-2">
                {person.reasons.map((reason) => (
                  <li key={reason.criterion} className="rounded-xl border border-line p-3 text-sm">
                    <p className="font-medium">
                      {reason.criterion} <span className="text-xs text-muted">{t(`kind.${reason.kind}`)}</span>
                    </p>
                    {reason.quote ? (
                      <blockquote className="mt-1.5 flex gap-2 text-xs leading-6 text-muted">
                        <Quote className="mt-1 size-3.5 shrink-0" strokeWidth={1.75} aria-hidden />
                        <span>
                          {reason.quote}
                          {reason.page ? ` (${t("page", { number: formatNumber(reason.page, locale) })})` : ""}
                        </span>
                      </blockquote>
                    ) : (
                      <p className="mt-1.5 text-xs text-muted">{t("noLine")}</p>
                    )}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
      <Dialog
        open={draft !== null}
        onClose={() => setDraft(null)}
        title={t("writeTo", { name: draft?.person.name ?? "" })}
        description={t("writeHint")}
        size="md"
        footer={
          <Button variant="primary" loading={busy} disabled={(draft?.subject.trim().length ?? 0) < 3 || (draft?.body.trim().length ?? 0) < 20} onClick={() => void send()} icon={<Send className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("send")}
          </Button>
        }
      >
        {draft ? (
          <div className="flex flex-col gap-4" dir={draft.locale === "fa" ? "rtl" : "ltr"}>
            <Field label={t("subject")}>{(p) => <Input {...p} value={draft.subject} maxLength={200} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} />}</Field>
            <Field label={t("body")}>{(p) => <Textarea {...p} rows={10} value={draft.body} maxLength={4000} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />}</Field>
          </div>
        ) : null}
      </Dialog>
    </Card>
  );
}
