"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Checkbox, Input, Select, Switch, Textarea } from "@resana/ui/input";
import { formatDateTime, formatNumber } from "@resana/ui/jalali";
import { FlaskConical, Plus, Trash2, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useSave } from "@/components/settings/use-save";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { stageName } from "@/lib/format";
import { ConditionRows } from "./condition-rows";
import { SentenceBox } from "./sentence-box";
import { ACTIONS, type ActionType, type AutomationRule, emptyRule, fieldLabel, MESSAGE_KINDS, type RuleAction, type RuleOptions, type RuleSpec, specOf, TRIGGERS, type Trigger, type TryResult } from "./types";

const VARIABLES = ["candidate.first_name", "job.title", "org.name", "portal.url"];

function fresh(type: ActionType, options: RuleOptions): RuleAction {
  switch (type) {
    case "send_message":
      return { type, template_kind: "reviewing", channels: ["email"] };
    case "invite_to_schedule":
      return { type, template_kind: "invite", channels: ["email"] };
    case "notify_team":
      return { type, to: "owner" };
    case "add_tag":
      return { type, tag: "" };
    case "assign_owner":
      return { type, user_id: options.members[0]?.user_id ?? "" };
    case "move_to_stage":
      return { type, stage_id: "" };
    default:
      return { type };
  }
}

function ready(rule: RuleSpec): boolean {
  if ((rule.trigger === "stage_entered" || rule.trigger === "time_in_stage") && !rule.stage_id) return false;
  if ((rule.trigger === "time_in_stage" || rule.trigger === "offer_waiting") && !rule.after_hours) return false;
  if (!rule.actions.length) return false;
  return rule.actions.every((a) => {
    if (a.type === "send_message") return Boolean(a.channels?.length) && (a.template_kind !== "custom" || Boolean(a.body?.trim()));
    if (a.type === "invite_to_schedule") return Boolean(a.channels?.length);
    if (a.type === "add_tag") return Boolean(a.tag?.trim());
    if (a.type === "assign_owner") return Boolean(a.user_id);
    if (a.type === "move_to_stage") return Boolean(a.stage_id);
    return true;
  });
}

function StagePicker({ id, value, options, onChange }: { id?: string; value: string | null | undefined; options: RuleOptions; onChange: (id: string) => void }) {
  const t = useTranslations("automation");
  const locale = useLocale() as "fa" | "en";
  const several = new Set(options.stages.map((s) => s.pipeline_id)).size > 1;
  return (
    <Select id={id} aria-label={id ? undefined : t("stage")} value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t("chooseStage")}</option>
      {options.stages
        .filter((s) => !["hired", "rejected"].includes(s.category))
        .map((s) => (
          <option key={s.id} value={s.id}>
            {several ? `${s.pipeline} · ` : ""}
            {stageName(s, locale)}
          </option>
        ))}
    </Select>
  );
}

function ActionRow({ action, options, onChange, onRemove }: { action: RuleAction; options: RuleOptions; onChange: (next: RuleAction) => void; onRemove: () => void }) {
  const t = useTranslations("automation");
  const outward = action.type === "send_message" || action.type === "invite_to_schedule";
  return (
    <li className="flex flex-col gap-3 rounded-xl border border-line p-3">
      <div className="flex items-center gap-2">
        <Select aria-label={t("action")} value={action.type} onChange={(e) => onChange(fresh(e.target.value as ActionType, options))} className="h-9">
          {ACTIONS.map((type) => (
            <option key={type} value={type}>
              {t(`actions.${type}`)}
            </option>
          ))}
        </Select>
        <Button size="sm" variant="ghost" aria-label={t("removeAction")} onClick={onRemove} icon={<Trash2 className="size-4" aria-hidden />} />
      </div>
      {action.type === "send_message" ? (
        <Select aria-label={t("message")} value={action.template_kind ?? "custom"} onChange={(e) => onChange({ ...action, template_kind: e.target.value })} className="h-9">
          {MESSAGE_KINDS.map((k) => (
            <option key={k} value={k}>
              {t(`kinds.${k}`)}
            </option>
          ))}
        </Select>
      ) : null}
      {action.type === "send_message" && (action.template_kind ?? "custom") === "custom" ? (
        <>
          <Input aria-label={t("subject")} placeholder={t("subject")} value={action.subject ?? ""} onChange={(e) => onChange({ ...action, subject: e.target.value })} className="h-9" />
          <Textarea aria-label={t("body")} placeholder={t("body")} value={action.body ?? ""} onChange={(e) => onChange({ ...action, body: e.target.value })} />
          <div className="flex flex-wrap gap-1.5">
            {VARIABLES.map((v) => (
              <button key={v} type="button" onClick={() => onChange({ ...action, body: `${action.body ?? ""}{{${v}}}` })} className="rounded-full border border-line px-2.5 py-1 font-latin text-xs text-muted hover:text-fg" dir="ltr">
                {v}
              </button>
            ))}
          </div>
        </>
      ) : null}
      {outward ? (
        <div className="flex flex-wrap gap-4">
          {["email", "sms"].map((channel) => (
            <Checkbox
              key={channel}
              label={t(`channels.${channel}`)}
              checked={action.channels?.includes(channel) ?? false}
              onChange={(e) => onChange({ ...action, channels: e.target.checked ? [...(action.channels ?? []), channel] : (action.channels ?? []).filter((c) => c !== channel) })}
            />
          ))}
        </div>
      ) : null}
      {action.type === "notify_team" ? (
        <div className="grid min-w-0 gap-2">
          <Select aria-label={t("who")} value={action.to ?? "owner"} onChange={(e) => onChange({ ...action, to: e.target.value })} className="h-9">
            <option value="owner">{t("owner")}</option>
            <option value="team">{t("team")}</option>
          </Select>
          <Field label={t("note")}>
            {(props) => (
              <Textarea
                {...props}
                dir="auto"
                rows={3}
                value={action.note ?? ""}
                maxLength={300}
                onChange={(e) => onChange({ ...action, note: e.target.value || null })}
                className="resize-y"
              />
            )}
          </Field>
        </div>
      ) : null}
      {action.type === "add_tag" ? <Input aria-label={t("tag")} placeholder={t("tag")} list="known-tags" value={action.tag ?? ""} maxLength={40} onChange={(e) => onChange({ ...action, tag: e.target.value })} className="h-9" /> : null}
      {action.type === "assign_owner" ? (
        <Select aria-label={t("person")} value={action.user_id ?? ""} onChange={(e) => onChange({ ...action, user_id: e.target.value })} className="h-9">
          {options.members.map((m) => (
            <option key={m.user_id} value={m.user_id}>
              {m.name}
            </option>
          ))}
        </Select>
      ) : null}
      {action.type === "move_to_stage" ? <StagePicker value={action.stage_id} options={options} onChange={(stage_id) => onChange({ ...action, stage_id })} /> : null}
    </li>
  );
}

function TryOut({ result, options }: { result: TryResult; options: RuleOptions }) {
  const t = useTranslations("automation.try");
  const fields = useTranslations("conditions.fields");
  const locale = useLocale() as "fa" | "en";
  const nameOf = (key: string) => {
    const own = options.fields.find((f) => f.key === key);
    return own ? fieldLabel(own, locale) : fields.has(key) ? fields(key) : key;
  };
  return (
    <section aria-live="polite" className="rounded-xl border border-line bg-surface-2 p-4 text-sm">
      <p className="font-semibold">{t("result", { matched: result.matched, examined: result.examined, days: result.days })}</p>
      <p className="mt-1 text-muted">{result.messages ? t("messages", { count: result.messages }) : t("noMessages")}</p>
      {Object.keys(result.blocked_by).length ? (
        <p className="mt-1 text-muted">
          {t("blocked")} {Object.entries(result.blocked_by).map(([k, n]) => `${nameOf(k)} (${formatNumber(n, locale)})`).join(locale === "fa" ? "، " : ", ")}
        </p>
      ) : null}
      {result.sample.length ? (
        <ul className="mt-3 divide-y divide-line border-t border-line">
          {result.sample.map((row, i) => (
            <li key={`${row.application_id}-${i}`} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className="min-w-0">
                <Link href={`/jobs/${row.job_id}/pipeline?app=${row.application_id}`} className="font-medium hover:underline">
                  {row.name}
                </Link>
                <span className="text-muted"> · {locale === "fa" ? row.job_title : (row.job_title_en ?? row.job_title)}</span>
              </span>
              <span className="flex items-center gap-2 text-xs text-muted">
                {formatDateTime(row.at, locale)}
                <Badge tone={row.matched ? "ink" : "neutral"}>{row.matched ? t("yes") : t("no")}</Badge>
              </span>
            </li>
          ))}
        </ul>
      ) : null}
      {result.preview
        .filter((p) => p.body)
        .map((p, i) => (
          <figure key={i} className="mt-3 rounded-xl border border-line bg-surface p-3">
            <figcaption className="text-xs text-muted">{t("preview")}</figcaption>
            {p.subject ? <p className="mt-1 font-semibold">{p.subject}</p> : null}
            <p className="mt-1 whitespace-pre-wrap leading-7">{p.body}</p>
          </figure>
        ))}
    </section>
  );
}

export function RuleEditor({ rule, jobId, options, onClose }: { rule: AutomationRule | null; jobId: string | null; options: RuleOptions; onClose: () => void }) {
  const t = useTranslations("automation");
  const common = useTranslations("common");
  const router = useRouter();
  const saving = useSave();
  const trying = useSave();
  const [draft, setDraft] = useState<RuleSpec>(rule ? specOf(rule) : emptyRule(jobId));
  const [result, setResult] = useState<TryResult | null>(null);
  const patch = (next: Partial<RuleSpec>) => {
    setDraft((d) => ({ ...d, ...next }));
    setResult(null);
  };
  const byDays = draft.after_hours !== null && draft.after_hours % 24 === 0;
  const timed = draft.trigger === "time_in_stage" || draft.trigger === "offer_waiting";
  const staged = draft.trigger === "stage_entered" || draft.trigger === "time_in_stage";
  const clean = { ...draft, conditions: draft.conditions.filter((c) => c.op === "empty" || c.op === "not_empty" || c.value !== "") };

  async function save() {
    const done = await saving.run(() => (rule ? api(`/v1/automation-rules/${rule.id}`, { method: "PATCH", body: clean }) : api("/v1/automation-rules", { body: clean })), rule ? t("updated") : t("created"));
    if (done) {
      onClose();
      router.refresh();
    }
  }

  async function test() {
    const out = await trying.run(() => api<TryResult>("/v1/automation-rules/try", { body: { rule: clean, days: 90 } }), t("try.done"));
    if (out) setResult(out);
  }

  return (
    <Dialog
      open
      side
      onClose={onClose}
      closeLabel={common("close")}
      title={rule ? t("edit") : t("new")}
      description={jobId ? t("scopeJob") : t("scopeOrg")}
      footer={
        <>
          <Button variant="outline" loading={trying.busy} disabled={!ready(draft)} onClick={test} icon={<FlaskConical className="size-4" aria-hidden />} className="me-auto">
            {t("try.button")}
          </Button>
          <Button variant="ghost" onClick={onClose}><X aria-hidden />
            {common("cancel")}
          </Button>
          <Button variant="primary" loading={saving.busy} disabled={!ready(draft)} onClick={save}>
            {common("save")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-5">
        {rule ? null : (
          <SentenceBox<{ available: boolean; rule: RuleSpec | null; problems: string[]; left_out: string[] }>
            path="/v1/automation-rules/write"
            jobId={jobId}
            label={t("sentence")}
            placeholder={t("sentenceHint")}
            examples={[t("examples.wait"), t("examples.invite")]}
            onWritten={(out) => {
              if (out.rule) patch({ ...specOf(out.rule), enabled: true });
            }}
          />
        )}
        <Field label={t("name")}>{(p) => <Input {...p} value={draft.name} maxLength={120} placeholder={t("nameHint")} onChange={(e) => patch({ name: e.target.value })} />}</Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t("when")}>
            {(p) => (
              <Select {...p} value={draft.trigger} onChange={(e) => patch({ trigger: e.target.value as Trigger })}>
                {TRIGGERS.map((trigger) => (
                  <option key={trigger} value={trigger}>
                    {t(`triggers.${trigger}`)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          {staged ? <Field label={t("stage")}>{(p) => <StagePicker id={p.id} value={draft.stage_id} options={options} onChange={(stage_id) => patch({ stage_id: stage_id || null })} />}</Field> : null}
          {timed ? (
            <Field label={t("after")}>
              {(p) => (
                <div className="flex gap-2">
                  <Input {...p} type="number" min={1} max={2160} value={draft.after_hours === null ? "" : byDays ? draft.after_hours / 24 : draft.after_hours} onChange={(e) => patch({ after_hours: e.target.value ? Number(e.target.value) * (byDays || draft.after_hours === null ? 24 : 1) : null })} />
                  <Select aria-label={t("unit")} value={byDays || draft.after_hours === null ? "days" : "hours"} onChange={(e) => patch({ after_hours: draft.after_hours === null ? null : e.target.value === "days" ? Math.max(1, Math.round(draft.after_hours / 24)) * 24 : (draft.after_hours / 24) * 24 + (draft.after_hours % 24 === 0 ? 1 : 0) })}>
                    <option value="days">{t("days")}</option>
                    <option value="hours">{t("hours")}</option>
                  </Select>
                </div>
              )}
            </Field>
          ) : null}
        </div>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">{t("only")}</legend>
          <ConditionRows conditions={draft.conditions} match={draft.match} fields={options.fields} tags={options.tags} onChange={patch} />
        </fieldset>
        <fieldset>
          <legend className="mb-2 text-sm font-medium">{t("then")}</legend>
          <ul className="flex flex-col gap-2">
            {draft.actions.map((action, index) => (
              <ActionRow
                key={index}
                action={action}
                options={options}
                onChange={(next) => patch({ actions: draft.actions.map((a, i) => (i === index ? next : a)) })}
                onRemove={() => patch({ actions: draft.actions.filter((_, i) => i !== index) })}
              />
            ))}
          </ul>
          {draft.actions.length < 6 ? (
            <Button size="sm" variant="ghost" className="mt-2" onClick={() => patch({ actions: [...draft.actions, fresh("notify_team", options)] })} icon={<Plus className="size-4" aria-hidden />}>
              {t("addAction")}
            </Button>
          ) : null}
        </fieldset>
        <div className="flex flex-col gap-3 rounded-xl border border-line p-4 text-sm">
          <div className="flex items-center justify-between gap-4">
            <span>
              <span className="font-medium">{t("approval")}</span>
              <span className="block text-xs text-muted">{t("approvalHint")}</span>
            </span>
            <Switch checked={draft.approval} onChange={(approval) => patch({ approval })} label={t("approval")} />
          </div>
          {timed ? (
            <div className="flex items-center justify-between gap-4">
              <span>
                <span className="font-medium">{t("existing")}</span>
                <span className="block text-xs text-muted">{t("existingHint")}</span>
              </span>
              <Switch checked={draft.include_existing} onChange={(include_existing) => patch({ include_existing })} label={t("existing")} />
            </div>
          ) : null}
        </div>
        {result ? <TryOut result={result} options={options} /> : null}
      </div>
    </Dialog>
  );
}
