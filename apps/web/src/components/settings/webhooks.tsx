"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Input } from "@resana/ui/input";
import { Plus, Send, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useSave } from "./use-save";

const EVENTS = [
  "kadr.job.published",
  "kadr.job.closed",
  "kadr.application.received",
  "kadr.application.stage_changed",
  "kadr.candidate.hired",
  "kadr.offer.sent",
  "kadr.offer.answered",
  "kadr.offer.expiring",
  "kadr.offer.withdrawn",
  "kadr.offer.approval_requested",
  "kadr.job.approval_requested",
  "kadr.application.silent",
  "kadr.interview.scheduled",
  "kadr.candidate.merged",
  "kadr.candidate.deleted",
];

interface Subscription {
  id: string;
  url: string;
  events: string[];
  status: string;
}

export function WebhooksSettings({ subscriptions }: { subscriptions: Subscription[] }) {
  const t = useTranslations("settings.webhooks");
  const s = useTranslations("settings");
  const router = useRouter();
  const { busy, run } = useSave();
  const [url, setUrl] = useState("");
  const [events, setEvents] = useState<string[]>(["kadr.application.received"]);
  const [secret, setSecret] = useState<string | null>(null);

  async function add(event: React.FormEvent) {
    event.preventDefault();
    const created = await run(() => api<Subscription & { secret?: string }>("/v1/webhooks", { method: "POST", body: { url: url.trim(), events } }));
    if (created) {
      setSecret(created.secret ?? null);
      setUrl("");
      router.refresh();
    }
  }

  return (
    <Card>
      <CardHeader title={s("sections.webhooks")} description={t("hint")} />
      <CardBody className="flex flex-col gap-5">
        {secret ? (
          <div role="status" className="rounded-xl bg-copper/10 p-4 text-sm">
            <p>{t("secret")}</p>
            <code dir="ltr" className="mt-2 block break-all rounded-lg bg-surface p-2 font-mono text-xs">
              {secret}
            </code>
          </div>
        ) : null}
        {subscriptions.length === 0 ? (
          <p className="text-sm text-muted">{t("empty")}</p>
        ) : (
          <ul className="divide-y divide-line rounded-xl border border-line">
            {subscriptions.map((sub) => (
              <li key={sub.id} className="flex flex-col gap-2 p-4 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <code dir="ltr" className="min-w-0 flex-1 truncate font-mono text-xs">
                    {sub.url}
                  </code>
                  <Badge tone={sub.status === "active" ? "success" : "neutral"}>{t.has(`status.${sub.status}`) ? t(`status.${sub.status}`) : sub.status}</Badge>
                  <Button size="sm" variant="ghost" onClick={() => run(() => api(`/v1/webhooks/${sub.id}/test`, { method: "POST" }), t("tested"))} icon={<Send className="size-4" aria-hidden />}>
                    {t("test")}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={async () => {
                      if ((await run(() => api(`/v1/webhooks/${sub.id}`, { method: "DELETE" }))) !== null) router.refresh();
                    }}
                    icon={<Trash2 className="size-4" strokeWidth={1.75} aria-hidden />}
                  >
                    {t("remove")}
                  </Button>
                </div>
                <div className="flex flex-wrap gap-1">
                  {sub.events.map((e) => (
                    <Badge key={e} tone="neutral" className="font-mono">
                      {e}
                    </Badge>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={add} className="flex flex-col gap-3">
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("url")}
            <Input type="url" dir="ltr" placeholder="https://" value={url} onChange={(e) => setUrl(e.target.value)} required />
          </label>
          <fieldset>
            <legend className="mb-2 text-sm font-medium">{t("events")}</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {EVENTS.map((e) => (
                <label key={e} className="flex items-center gap-2 font-mono text-xs">
                  <input
                    type="checkbox"
                    checked={events.includes(e)}
                    onChange={() => setEvents((current) => (current.includes(e) ? current.filter((x) => x !== e) : [...current, e]))}
                    className="size-4 accent-sky-700"
                  />
                  {e}
                </label>
              ))}
            </div>
          </fieldset>
          <Button type="submit" variant="outline" className="self-start" loading={busy} disabled={!/^https?:\/\//.test(url.trim()) || events.length === 0} icon={<Plus className="size-4" aria-hidden />}>
            {t("add")}
          </Button>
        </form>
      </CardBody>
    </Card>
  );
}
