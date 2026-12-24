"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Avatar } from "@resana/ui/feedback";
import { Input, Select } from "@resana/ui/input";
import { Send } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useSave } from "./use-save";

const INVITE_ROLES = ["recruiter", "hiring_manager", "interviewer", "viewer", "admin"] as const;

export function MembersSettings({ members, canInvite }: { members: { user_id: string; name: string; email: string; role: string }[]; canInvite: boolean }) {
  const t = useTranslations("settings.members");
  const s = useTranslations("settings");
  const router = useRouter();
  const { busy, run } = useSave();
  const [form, setForm] = useState({ name: "", email: "", role: "recruiter" as (typeof INVITE_ROLES)[number] });

  async function invite(event: React.FormEvent) {
    event.preventDefault();
    const ok = await run(() => api("/v1/members/invitations", { method: "POST", body: form }), t("invited"));
    if (ok !== null) {
      setForm({ name: "", email: "", role: form.role });
      router.refresh();
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader title={s("sections.members")} />
        <ul className="divide-y divide-line">
          {members.map((m) => (
            <li key={m.user_id} className="flex items-center gap-3 px-5 py-3">
              <Avatar name={m.name} size={36} />
              <span className="min-w-0 flex-1">
                <span className="block truncate font-bold">{m.name}</span>
                <span className="block truncate text-sm text-muted" dir="ltr">
                  {m.email}
                </span>
              </span>
              <Badge tone={m.role === "owner" || m.role === "admin" ? "violet" : "neutral"}>{t.has(`roles.${m.role}`) ? t(`roles.${m.role}`) : m.role}</Badge>
            </li>
          ))}
        </ul>
      </Card>
      {canInvite ? (
        <Card>
          <CardHeader title={t("invite")} />
          <CardBody>
            <form onSubmit={invite} className="grid gap-4 sm:grid-cols-[1fr_1fr_12rem_auto] sm:items-end">
              <label className="flex flex-col gap-1.5 text-sm font-medium">
                {t("name")}
                <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required minLength={2} />
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium">
                {t("email")}
                <Input type="email" dir="ltr" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium">
                {t("role")}
                <Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as (typeof INVITE_ROLES)[number] })}>
                  {INVITE_ROLES.map((r) => (
                    <option key={r} value={r}>
                      {t(`roles.${r}`)}
                    </option>
                  ))}
                </Select>
              </label>
              <Button type="submit" variant="primary" loading={busy} disabled={form.name.trim().length < 2 || !form.email.includes("@")} icon={<Send className="size-4" aria-hidden />}>
                {t("send")}
              </Button>
            </form>
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}
