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
import { useState } from "react";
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
  channel: string;
  subject: string | null;
  body: string;
  sms?: { encoding: string; characters: number; parts: number };
}

export function MessagesTab({ applicationId }: { applicationId: string }) {
  const t = useTranslations("messages");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const client = useQueryClient();
  const list = useQuery({
    queryKey: ["messages", applicationId],
    queryFn: () => api<{ items: Message[] }>(`/v1/applications/${applicationId}/messages`),
  });
  const [kind, setKind] = useState<Kind>("followup");
  const [channels, setChannels] = useState<{ email: boolean; sms: boolean }>({ email: true, sms: false });
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [notes, setNotes] = useState("");
  const [inbound, setInbound] = useState("");
  const [drafted, setDrafted] = useState<Draft | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState<"draft" | "preview" | "send" | null>(null);

  const lastInbound = list.data?.items.find((m) => m.direction === "in");
  const chosen = (["email", "sms"] as const).filter((c) => channels[c]);

  function fail(error: unknown) {
    toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
  }

  async function draft() {
    setBusy("draft");
    try {
      const res = await api<Draft>(`/v1/applications/${applicationId}/messages/draft`, {
        body: {
          kind,
          notes: notes.trim() || null,
          candidate_message: kind === "reply" ? inbound.trim() || lastInbound?.body || null : null,
        },
      });
      setDrafted(res);
      setBody(res.body);
      if (res.subject) setSubject(res.subject);
      setPreview(null);
    } catch (error) {
      fail(error);
    } finally {
      setBusy(null);
    }
  }

  async function showPreview() {
    setBusy("preview");
    try {
      setPreview(
        await api<Preview>("/v1/messages/preview", {
          body: { channel: chosen.includes("sms") && !chosen.includes("email") ? "sms" : "email", subject: subject || null, body, application_id: applicationId },
        }),
      );
    } catch (error) {
      fail(error);
    } finally {
      setBusy(null);
    }
  }

  async function send() {
    setBusy("send");
    try {
      await api(`/v1/applications/${applicationId}/messages`, {
        body: { kind: kind === "followup" || kind === "reply" ? "custom" : kind, channels: chosen, subject: subject || null, body },
      });
      toast.push({ tone: "success", title: t("sent") });
      setBody("");
      setSubject("");
      setNotes("");
      setDrafted(null);
      setPreview(null);
      await client.invalidateQueries({ queryKey: ["messages", applicationId] });
      await client.invalidateQueries({ queryKey: ["activity", applicationId] });
    } catch (error) {
      fail(error);
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <section aria-labelledby={`compose-${applicationId}`} className="flex flex-col gap-3 rounded-xl border border-line p-3">
        <h3 id={`compose-${applicationId}`} className="text-sm font-bold">
          <Send aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
          {t("compose")}
        </h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t("kind")}>
            {(p) => (
              <Select {...p} value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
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
                  <input type="checkbox" checked={channels[c]} onChange={(e) => setChannels((s) => ({ ...s, [c]: e.target.checked }))} className="accent-sky-700" />
                  {t(`channel.${c}`)}
                </label>
              ))}
            </div>
          </fieldset>
        </div>
        {kind === "reply" ? (
          <Field label={t("candidateWrote")} hint={lastInbound ? t("lastInboundHint") : undefined}>
            {(p) => <Textarea {...p} rows={2} value={inbound} placeholder={lastInbound?.body.slice(0, 140)} onChange={(e) => setInbound(e.target.value)} />}
          </Field>
        ) : null}
        <Field label={t("notes")} hint={t("notesHint")}>
          {(p) => <Textarea {...p} rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />}
        </Field>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" onClick={draft} loading={busy === "draft"} icon={<Sparkles className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("draft")}
          </Button>
          {drafted ? (
            <span role="status" className={cn("text-xs", drafted.available ? "text-muted" : "text-copper-700 dark:text-copper")}>
              {drafted.available ? t("drafted", { model: drafted.model ?? "" }) : t("assistantUnavailable")}
            </span>
          ) : null}
        </div>
        {channels.email ? (
          <Field label={t("subject")}>{(p) => <Input {...p} value={subject} maxLength={200} onChange={(e) => setSubject(e.target.value)} />}</Field>
        ) : null}
        <Field label={t("body")} hint={t("bodyHint", { example: "{{ portal.url }}" })}>
          {(p) => <Textarea {...p} rows={7} dir="auto" value={body} maxLength={5000} onChange={(e) => setBody(e.target.value)} />}
        </Field>
        <Refine
          maxLength={5000}
          surface="message"
          field="Message from a company to one applicant"
          facts={{ kind, channels: chosen }}
          actions={["clearer", "shorten", "friendly", "formal", "fix"]}
          value={body}
          onChange={(text) => {
            setBody(text);
            setPreview(null);
          }}
        />
        {preview ? (
          <div className="rounded-xl bg-surface-2 p-3 text-sm">
            <p className="mb-1 text-xs font-bold text-muted">{t("preview")}</p>
            {preview.subject ? <p className="font-bold">{preview.subject}</p> : null}
            <p className="whitespace-pre-wrap leading-7" dir="auto">
              {preview.body}
            </p>
            {preview.sms ? <p className="mt-2 text-xs text-muted">{t("smsParts", { parts: preview.sms.parts, characters: preview.sms.characters })}</p> : null}
          </div>
        ) : null}
        <div className="flex flex-wrap justify-end gap-2">
          <Button size="sm" variant="ghost" onClick={showPreview} loading={busy === "preview"} disabled={!body.trim()} icon={<Eye className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("previewButton")}
          </Button>
          <Button size="sm" variant="primary" onClick={send} loading={busy === "send"} disabled={!body.trim() || chosen.length === 0} icon={<Send className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("send")}
          </Button>
        </div>
      </section>
      {list.data && list.data.items.length === 0 ? <p className="text-sm text-muted">{t("empty")}</p> : null}
      <ul className="flex flex-col gap-3" aria-label={t("history")}>
        {(list.data?.items ?? []).map((m) => (
          <li key={m.id} className={cn("rounded-xl border p-3", m.direction === "in" ? "border-sky/40 bg-sky/5" : "border-line")}>
            <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
              {m.direction === "in" ? <ArrowDownLeft className="size-3.5" aria-hidden /> : <ArrowUpRight className="size-3.5" aria-hidden />}
              <span className="font-semibold text-fg">{m.direction === "in" ? t("fromCandidate") : t("toCandidate")}</span>
              <Badge tone="neutral">{t(`channel.${m.channel}`)}</Badge>
              <Badge tone={STATUS_TONE[m.status] ?? "neutral"}>{t.has(`status.${m.status}`) ? t(`status.${m.status}`) : m.status}</Badge>
              <span className="ms-auto">{formatDateTime(m.sent_at ?? m.send_at ?? m.created_at, locale)}</span>
            </div>
            {m.subject ? <p className="mt-1.5 text-sm font-bold">{m.subject}</p> : null}
            <p className="mt-1 whitespace-pre-wrap text-sm leading-7" dir="auto">
              {m.body}
            </p>
            {m.error ? <p className="mt-1 text-xs text-danger-700 dark:text-red-copper">{m.error}</p> : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
