"use client";

import { Badge, type BadgeTone } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Field } from "@resana/ui/field";
import { Input, Select, Textarea } from "@resana/ui/input";
import { formatDateTime } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDownLeft, ArrowUpRight, Eye, Send, Sparkles } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { Refine } from "@/components/refine";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

const KINDS = ["followup", "ack", "reviewing", "invite", "reminder", "reply"] as const;
type Kind = (typeof KINDS)[number];

const STATUS_TONE: Record<string, BadgeTone> = {
  sent: "success",
  delivered: "success",
  received: "sky",
  scheduled: "violet",
  held: "copper",
  failed: "danger",
  cancelled: "neutral",
};

interface Message {
  id: string;
  direction: "out" | "in";
  kind: string;
  channel: "email" | "sms";
  subject: string | null;
  body: string;
  status: string;
  send_at: string | null;
  sent_at: string | null;
  sms_parts: number | null;
  error: string | null;
  created_at: string;
  hold_reason: string | null;
}

interface Draft {
  available: boolean;
  subject: string | null;
  body: string;
  model: string | null;
}

interface Preview {
  channel: Message["channel"];
  subject: string | null;
  body: string;
  sms?: { encoding: string; characters: number; parts: number };
}

const initial = {
  kind: "followup" as Kind,
  channels: { email: true, sms: false },
  subject: "",
  body: "",
  notes: "",
  inbound: "",
};

export function MessagesTab({ applicationId }: { applicationId: string }) {
  return <Conversation key={applicationId} applicationId={applicationId} />;
}

function Conversation({ applicationId }: { applicationId: string }) {
  const t = useTranslations("messages");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ["messages", applicationId],
    queryFn: () => api<{ items: Message[] }>(`/v1/applications/${applicationId}/messages`),
  });
  const [composer, setComposer] = useState(initial);
  const { kind, channels, subject, body, notes, inbound } = composer;
  const revision = useRef(0);
  const [drafted, setDrafted] = useState<Draft | null>(null);
  const [previews, setPreviews] = useState<Preview[]>([]);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState<"draft" | "preview" | "send" | null>(null);

  const lastInbound = list.data?.items.find((m) => m.direction === "in");
  const chosen = (["email", "sms"] as const).filter((c) => channels[c]);

  function edit(change: Partial<typeof initial>) {
    revision.current += 1;
    setComposer((current) => ({ ...current, ...change }));
    setPreviews([]);
    setDrafted(null);
  }

  function fail(error: unknown) {
    toast.push({
      tone: "error",
      title: common("errorTitle"),
      description: error instanceof ApiError ? error.message : undefined,
    });
  }

  async function draft() {
    if (busy) return;
    const requested = revision.current;
    setBusy("draft");
    try {
      const res = await api<Draft>(`/v1/applications/${applicationId}/messages/draft`, {
        body: {
          kind,
          notes: notes.trim() || null,
          candidate_message: kind === "reply" ? inbound.trim() || lastInbound?.body || null : null,
        },
      });
      if (requested !== revision.current) {
        toast.push({ tone: "info", title: t("keptChanges") });
        return;
      }
      if (!res.body?.trim() || res.body.length > 5000 || (res.subject?.length ?? 0) > 200) {
        toast.push({ tone: "error", title: t("noDraft") });
        return;
      }
      edit({ body: res.body, subject: res.subject || subject });
      setDrafted(res);
    } catch (error) {
      fail(error);
    } finally {
      setBusy(null);
    }
  }

  async function showPreview() {
    if (busy || !chosen.length || !body.trim()) return;
    const requested = revision.current;
    setBusy("preview");
    setPreviews([]);
    try {
      const results = await Promise.all(
        chosen.map((channel) =>
          api<Preview>("/v1/messages/preview", {
            body: {
              channel,
              subject: channel === "email" ? subject || null : null,
              body,
              application_id: applicationId,
            },
          }),
        ),
      );
      if (requested === revision.current) setPreviews(results);
    } catch (error) {
      if (requested === revision.current) fail(error);
    } finally {
      setBusy(null);
    }
  }

  async function send() {
    if (busy || !chosen.length || !body.trim()) return;
    const submitted = revision.current;
    setBusy("send");
    setNotice("");
    try {
      const result = await api<{ items: Message[] }>(`/v1/applications/${applicationId}/messages`, {
        body: {
          kind: kind === "followup" || kind === "reply" ? "custom" : kind,
          channels: chosen,
          subject: channels.email ? subject || null : null,
          body,
        },
      });
      const rows = result?.items;
      if (
        !Array.isArray(rows) ||
        !rows.length ||
        !rows.every(
          (row) =>
            row?.id &&
            row.direction === "out" &&
            chosen.includes(row.channel) &&
            ["scheduled", "sent", "delivered"].includes(row.status),
        )
      ) {
        setNotice(t("checkHistory"));
        return;
      }
      const missing = chosen.find((channel) => !rows.some((row) => row.channel === channel));
      if (missing) {
        setNotice(
          t("partial", {
            queued: t(`channel.${rows[0]!.channel}`),
            missing: t(`channel.${missing}`),
          }),
        );
        if (submitted === revision.current) {
          edit({ channels: { email: missing === "email", sms: missing === "sms" } });
        }
        return;
      }
      toast.push({ tone: "success", title: t("sent") });
      if (submitted === revision.current) edit({ body: "", subject: "", notes: "", inbound: "" });
    } catch (error) {
      if (error instanceof ApiError && error.status >= 400 && error.status < 500) fail(error);
      else setNotice(t("checkHistory"));
    } finally {
      void client.invalidateQueries({ queryKey: ["messages", applicationId] });
      void client.invalidateQueries({ queryKey: ["activity", applicationId] });
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <section
        aria-labelledby={`compose-${applicationId}`}
        className="flex flex-col gap-3 rounded-xl border border-line p-3"
      >
        <h3 id={`compose-${applicationId}`} className="text-sm font-bold">
          <Send
            aria-hidden
            className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted"
          />
          {t("compose")}
        </h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("kind")}>
            {(p) => (
              <Select {...p} value={kind} onChange={(e) => edit({ kind: e.target.value as Kind })}>
                {KINDS.map((k) => (
                  <option key={k} value={k}>
                    {t(`kinds.${k}`)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <fieldset className="flex flex-col gap-1.5">
            <legend className="mb-1.5 text-sm font-medium">{t("channels")}</legend>
            <div className="flex gap-4 text-sm">
              {(["email", "sms"] as const).map((c) => (
                <label key={c} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={channels[c]}
                    onChange={(e) => edit({ channels: { ...channels, [c]: e.target.checked } })}
                    className="accent-sky-700"
                  />
                  {t(`channel.${c}`)}
                </label>
              ))}
            </div>
            {chosen.length > 1 ? <p className="text-xs text-muted">{t("channelHint")}</p> : null}
          </fieldset>
        </div>
        {kind === "reply" ? (
          <Field label={t("candidateWrote")} hint={lastInbound ? t("lastInboundHint") : undefined}>
            {(p) => (
              <Textarea
                {...p}
                rows={2}
                value={inbound}
                placeholder={lastInbound?.body.slice(0, 140)}
                onChange={(e) => edit({ inbound: e.target.value })}
              />
            )}
          </Field>
        ) : null}
        <Field label={t("notes")} hint={t("notesHint")}>
          {(p) => (
            <Textarea
              {...p}
              rows={2}
              value={notes}
              onChange={(e) => edit({ notes: e.target.value })}
            />
          )}
        </Field>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={draft}
            disabled={!!busy}
            loading={busy === "draft"}
            icon={<Sparkles className="size-4" strokeWidth={1.75} aria-hidden />}
          >
            {t("draft")}
          </Button>
          {drafted ? (
            <span
              role="status"
              className={cn(
                "text-xs",
                drafted.available ? "text-muted" : "text-copper-700 dark:text-copper",
              )}
            >
              {drafted.available
                ? t("drafted", { model: drafted.model ?? "" })
                : t("assistantUnavailable")}
            </span>
          ) : null}
        </div>
        {channels.email ? (
          <Field label={t("subject")}>
            {(p) => (
              <Input
                {...p}
                value={subject}
                maxLength={200}
                onChange={(e) => edit({ subject: e.target.value })}
              />
            )}
          </Field>
        ) : null}
        <Field label={t("body")} hint={t("bodyHint", { example: "{{ portal.url }}" })}>
          {(p) => (
            <Textarea
              {...p}
              rows={7}
              dir="auto"
              value={body}
              maxLength={5000}
              onChange={(e) => edit({ body: e.target.value })}
            />
          )}
        </Field>
        <Refine
          maxLength={5000}
          surface="message"
          field="Message from a company to one applicant"
          facts={{ kind, channels: chosen }}
          actions={["clearer", "shorten", "friendly", "formal", "fix"]}
          value={body}
          onChange={(text) => edit({ body: text })}
        />
        {previews.map((preview) => (
          <div key={preview.channel} className="rounded-xl bg-surface-2 p-3 text-sm">
            <p className="mb-1 text-xs font-bold text-muted">
              {t("preview")} · {t(`channel.${preview.channel}`)}
            </p>
            {preview.subject ? <p className="font-bold">{preview.subject}</p> : null}
            <p className="whitespace-pre-wrap leading-7" dir="auto">
              {preview.body}
            </p>
            {preview.sms ? (
              <p className="mt-2 text-xs text-muted">
                {t("smsParts", { parts: preview.sms.parts, characters: preview.sms.characters })}
              </p>
            ) : null}
          </div>
        ))}
        {notice ? (
          <p role="alert" className="text-sm text-copper-700 dark:text-copper">
            {notice}
          </p>
        ) : null}
        <div className="flex flex-wrap justify-end gap-2">
          <Button
            size="sm"
            variant="ghost"
            onClick={showPreview}
            loading={busy === "preview"}
            disabled={!!busy || !body.trim() || !chosen.length}
            icon={<Eye className="size-4" strokeWidth={1.75} aria-hidden />}
          >
            {t("previewButton")}
          </Button>
          <Button
            size="sm"
            variant="primary"
            onClick={send}
            loading={busy === "send"}
            disabled={!!busy || !body.trim() || !chosen.length}
            icon={<Send className="size-4" strokeWidth={1.75} aria-hidden />}
          >
            {t("send")}
          </Button>
        </div>
      </section>
      {list.isFetching ? (
        <p role="status" className="text-sm text-muted">
          {common("loading")}
        </p>
      ) : list.isError ? (
        <div className="flex flex-wrap items-center gap-2">
          <p role="alert" className="text-sm text-danger-700 dark:text-red-copper">
            {t("historyFailed")}
          </p>
          <Button size="sm" onClick={() => void list.refetch()}>
            {t("retryHistory")}
          </Button>
        </div>
      ) : list.data?.items.length === 0 ? (
        <p className="text-sm text-muted">{t("empty")}</p>
      ) : null}
      <ul className="flex flex-col gap-3" aria-label={t("history")}>
        {(list.data?.items ?? []).map((m) => (
          <li
            key={m.id}
            className={cn(
              "rounded-xl border p-3",
              m.direction === "in" ? "border-sky/40 bg-sky/5" : "border-line",
            )}
          >
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
              {m.direction === "in" ? (
                <ArrowDownLeft className="size-3.5" aria-hidden />
              ) : (
                <ArrowUpRight className="size-3.5" aria-hidden />
              )}
              <span className="font-semibold text-fg">
                {m.direction === "in" ? t("fromCandidate") : t("toCandidate")}
              </span>
              <Badge tone="neutral">{t(`channel.${m.channel}`)}</Badge>
              <Badge tone={STATUS_TONE[m.status] ?? "neutral"}>
                {t.has(`status.${m.status}`) ? t(`status.${m.status}`) : m.status}
              </Badge>
              <span className="ms-auto">
                {formatDateTime(m.sent_at ?? m.send_at ?? m.created_at, locale)}
              </span>
            </div>
            {m.subject ? <p className="mt-1.5 text-sm font-bold">{m.subject}</p> : null}
            <p className="mt-1 whitespace-pre-wrap text-sm leading-7" dir="auto">
              {m.body}
            </p>
            {m.error ? (
              <p className="mt-1 text-xs text-danger-700 dark:text-red-copper">{m.error}</p>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
