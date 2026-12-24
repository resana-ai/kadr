"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Dialog } from "@resana/ui/dialog";
import { Avatar, EmptyState } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Select } from "@resana/ui/input";
import { relativeTime } from "@resana/ui/jalali";
import { SectionTitle } from "@resana/ui/section-title";
import { useToast } from "@resana/ui/toast";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { HeartHandshake, Link2, UserPlus, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { CopyButton } from "@/components/copy-button";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { Member } from "@/lib/types";

interface ReferralRow {
  id: string;
  job_id: string;
  referrer_user_id: string;
  referrer_name: string | null;
  application_id: string | null;
  candidate_name: string | null;
  relationship: string | null;
  status: string;
  source: string;
  link_code: string | null;
  url: string | null;
  applies: number | null;
  created_at: string;
}

const STATUS_TONE: Record<string, "neutral" | "sky" | "success" | "danger" | "violet"> = {
  link: "violet",
  active: "sky",
  applied: "sky",
  hired: "success",
  rejected: "danger",
  withdrawn: "neutral",
};

export function ReferralsPanel({ jobId, canManage }: { jobId: string; canManage: boolean }) {
  const t = useTranslations("referrals");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const client = useQueryClient();
  const [dialog, setDialog] = useState<"link" | "refer" | null>(null);
  const [referrer, setReferrer] = useState("");
  const [person, setPerson] = useState({ name: "", email: "", phone: "", relationship: "" });
  const [busy, setBusy] = useState(false);
  const [created, setCreated] = useState<string | null>(null);
  const list = useQuery({ queryKey: ["referrals", jobId], queryFn: () => api<{ items: ReferralRow[] }>(`/v1/referrals?job_id=${jobId}`) });
  const members = useQuery({ queryKey: ["members"], queryFn: () => api<{ items: Member[] }>("/v1/members"), enabled: dialog !== null });
  const links = (list.data?.items ?? []).filter((r) => r.link_code);
  const people = (list.data?.items ?? []).filter((r) => r.application_id);

  function close() {
    setDialog(null);
    setCreated(null);
    setReferrer("");
    setPerson({ name: "", email: "", phone: "", relationship: "" });
  }

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    try {
      await fn();
      await client.invalidateQueries({ queryKey: ["referrals", jobId] });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  const memberSelect = (
    <Field label={t("referrer")}>
      {(p) => (
        <Select {...p} value={referrer} onChange={(e) => setReferrer(e.target.value)}>
          <option value="">{members.isLoading ? common("loading") : t("chooseReferrer")}</option>
          {(members.data?.items ?? [])
            .filter((m) => m.active !== false)
            .map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.name}
              </option>
            ))}
        </Select>
      )}
    </Field>
  );

  return (
    <Card>
      <CardHeader
        title={t("title")}
        description={t("description")}
        icon={<HeartHandshake className="size-5" strokeWidth={1.75} aria-hidden />}
        action={
          canManage ? (
            <>
              <Button size="sm" variant="outline" onClick={() => setDialog("link")} icon={<Link2 className="size-4" aria-hidden />}>
                {t("newLink")}
              </Button>
              <Button size="sm" variant="soft" onClick={() => setDialog("refer")} icon={<UserPlus className="size-4" aria-hidden />}>
                {t("refer")}
              </Button>
            </>
          ) : null
        }
      />
      {list.data && list.data.items.length === 0 ? (
        <EmptyState art="people" title={t("empty")} description={t("emptyHint")} className="py-10" />
      ) : (
        <CardBody className="flex flex-col gap-6">
          {links.length ? (
            <section aria-labelledby="ref-links" className="flex flex-col gap-2">
              <SectionTitle as="h3" id="ref-links" className="text-sm font-bold">
                {t("links")}
              </SectionTitle>
              <ul className="flex flex-col gap-2">
                {links.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-line px-4 py-3">
                    <Avatar name={r.referrer_name ?? "?"} size={32} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-semibold">{r.referrer_name ?? r.referrer_user_id}</span>
                      <span className="block text-xs text-muted">{t("applies", { count: r.applies ?? 0 })}</span>
                    </span>
                    {r.url ? <CopyButton value={r.url} label={t("copyLink")} /> : null}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
          {people.length ? (
            <section aria-labelledby="ref-people" className="flex flex-col gap-2">
              <SectionTitle as="h3" id="ref-people" className="text-sm font-bold">
                {t("people")}
              </SectionTitle>
              <ul className="divide-y divide-line rounded-xl border border-line">
                {people.map((r) => (
                  <li key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-3">
                    <span className="min-w-0 flex-1">
                      <Link href={`/jobs/${jobId}/pipeline?app=${r.application_id}`} className="block truncate text-sm font-semibold hover:text-accent">
                        {r.candidate_name ?? t("anonymous")}
                      </Link>
                      <span className="block text-xs text-muted">
                        {t("referredBy", { name: r.referrer_name ?? r.referrer_user_id })}
                        {r.relationship ? ` · ${r.relationship}` : ""}
                        {r.source === "moaref" ? ` · ${t("viaMoaref")}` : ""} · {relativeTime(r.created_at, locale)}
                      </span>
                    </span>
                    <Badge tone={STATUS_TONE[r.status] ?? "neutral"}>{t.has(`status.${r.status}`) ? t(`status.${r.status}`) : r.status}</Badge>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </CardBody>
      )}

      <Dialog
        open={dialog === "link"}
        onClose={close}
        title={t("newLink")}
        description={t("newLinkHint")}
        size="sm"
        footer={
          created ? (
            <Button variant="primary" onClick={close}><X aria-hidden />
              {common("close")}
            </Button>
          ) : (
            <>
              <Button variant="ghost" onClick={close}><X aria-hidden />
                {common("cancel")}
              </Button>
              <Button
                variant="primary"
                loading={busy}
                disabled={!referrer}
                onClick={() =>
                  run(async () => {
                    const res = await api<{ url: string }>(`/v1/jobs/${jobId}/referral-links`, { body: { referrer_user_id: referrer } });
                    setCreated(res.url);
                  })
                }
              >
                {t("createLink")}
              </Button>
            </>
          )
        }
      >
        {created ? (
          <div className="flex flex-col gap-2">
            <p className="text-sm">{t("linkReady")}</p>
            <div className="flex items-center gap-2 rounded-xl bg-surface-2 p-3">
              <code className="min-w-0 flex-1 truncate font-latin text-xs" dir="ltr">
                {created}
              </code>
              <CopyButton value={created} label={t("copyLink")} />
            </div>
          </div>
        ) : (
          memberSelect
        )}
      </Dialog>

      <Dialog
        open={dialog === "refer"}
        onClose={close}
        title={t("refer")}
        description={t("referHint")}
        footer={
          <>
            <Button variant="ghost" onClick={close}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button
              variant="primary"
              loading={busy}
              disabled={!referrer || person.name.trim().length < 2 || !(person.email.trim() || person.phone.trim())}
              onClick={() =>
                run(async () => {
                  const res = await api<{ duplicate: boolean }>("/v1/referrals", {
                    body: {
                      job_id: jobId,
                      referrer_user_id: referrer,
                      name: person.name.trim(),
                      email: person.email.trim() || null,
                      phone: person.phone.trim() || null,
                      relationship: person.relationship.trim() || null,
                    },
                  });
                  toast.push({ tone: "success", title: res.duplicate ? t("duplicate") : t("added", { name: person.name.trim() }) });
                  close();
                })
              }
            >
              {t("submit")}
            </Button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">{memberSelect}</div>
          <Field label={t("name")} required className="sm:col-span-2">
            {(p) => <Input {...p} value={person.name} onChange={(e) => setPerson({ ...person, name: e.target.value })} autoComplete="off" />}
          </Field>
          <Field label={t("email")}>{(p) => <Input {...p} type="email" dir="ltr" value={person.email} onChange={(e) => setPerson({ ...person, email: e.target.value })} />}</Field>
          <Field label={t("phone")}>{(p) => <Input {...p} type="tel" dir="ltr" value={person.phone} onChange={(e) => setPerson({ ...person, phone: e.target.value })} />}</Field>
          <Field label={t("relationship")} hint={t("relationshipHint")} className="sm:col-span-2">
            {(p) => <Input {...p} value={person.relationship} onChange={(e) => setPerson({ ...person, relationship: e.target.value })} />}
          </Field>
        </div>
      </Dialog>
    </Card>
  );
}
