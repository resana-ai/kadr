"use client";

import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Checkbox, Input, Select, Switch } from "@resana/ui/input";
import { ArrowDown, ArrowUp, Plus, ShieldCheck, Trash2, TriangleAlert } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import type { ApprovalPerson, Member } from "@/lib/types";
import { readToman } from "@/lib/toman";
import { SaveBar } from "./save-bar";
import { useSave } from "./use-save";

export interface OfferStepSetting {
  name: string;
  approver_ids: string[];
  everyone: boolean;
  when: "always" | "above_amount" | "outside_range";
  amount: number | null;
}

export interface ApproverCheck {
  steps: { name: string; people: ApprovalPerson[]; no_active_approver: boolean; covered_by: ApprovalPerson[] }[];
  default: { people: ApprovalPerson[]; used: ApprovalPerson[]; no_active_approver: boolean };
}

const WHEN = ["always", "above_amount", "outside_range"] as const;
const MAX = 5;

function People({ members, gone, value, onChange, label }: { members: Member[]; gone: ApprovalPerson[]; value: string[]; onChange: (ids: string[]) => void; label: string }) {
  const t = useTranslations("settings.offerSteps");
  const left = value.filter((id) => !members.some((m) => m.user_id === id));
  return (
    <fieldset>
      <legend className="mb-2 text-sm font-medium">{label}</legend>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {left.map((id) => (
          <Checkbox key={id} checked label={t("left", { name: gone.find((g) => g.user_id === id)?.name ?? t("someone") })} onChange={() => onChange(value.filter((v) => v !== id))} />
        ))}
        {members.map((m) => (
          <Checkbox key={m.user_id} label={m.name} checked={value.includes(m.user_id)} onChange={(e) => onChange(e.target.checked ? [...value, m.user_id] : value.filter((v) => v !== m.user_id))} />
        ))}
      </div>
    </fieldset>
  );
}

function Warning({ text }: { text: string }) {
  return (
    <p role="status" className="flex gap-2 rounded-xl border border-line bg-surface-2 p-3 text-sm leading-6">
      <TriangleAlert className="mt-1 size-4 shrink-0" strokeWidth={1.75} aria-hidden />
      {text}
    </p>
  );
}

export function OfferSteps({ initial, defaults, members: all, check }: { initial: OfferStepSetting[]; defaults: string[]; members: Member[]; check: ApproverCheck }) {
  const t = useTranslations("settings.offerSteps");
  const locale = useLocale();
  const router = useRouter();
  const members = all.filter((m) => m.role !== "employee" && m.role !== "viewer");
  const active = new Set(members.map((m) => m.user_id));
  const [steps, setSteps] = useState(initial);
  const [fallback, setFallback] = useState(defaults);
  const [changed, setChanged] = useState(false);
  const { busy, run } = useSave();
  const gone = [...check.steps.flatMap((s) => s.people), ...check.default.people].filter((p) => !p.active);
  const covering = check.default.used.map((p) => p.name).filter(Boolean).join(locale === "fa" ? "، " : ", ");
  const valid = steps.every((s) => s.name.trim() && s.approver_ids.length && (s.when !== "above_amount" || (s.amount ?? 0) > 0));

  function update(next: OfferStepSetting[]) {
    setSteps(next);
    setChanged(true);
  }

  function patch(index: number, part: Partial<OfferStepSetting>) {
    update(steps.map((s, i) => (i === index ? { ...s, ...part } : s)));
  }

  function move(index: number, by: number) {
    const next = [...steps];
    const [step] = next.splice(index, 1);
    if (step) next.splice(index + by, 0, step);
    update(next);
  }

  async function save() {
    const done = await run(() => api("/v1/settings", { method: "PATCH", body: { offer_approval_steps: steps, offer_approver_ids: fallback } }));
    if (!done) return;
    setChanged(false);
    router.refresh();
  }

  return (
    <Card>
      <CardHeader title={t("title")} description={t("description")} icon={<ShieldCheck className="size-5" strokeWidth={1.75} aria-hidden />} />
      <CardBody className="flex flex-col gap-5">
        <People members={members} gone={gone} value={fallback} label={t("defaults")} onChange={(ids) => (setFallback(ids), setChanged(true))} />
        <p className="text-sm text-muted">{fallback.length ? t("defaultsHint") : t("defaultsNone", { names: covering })}</p>
        {fallback.length && !fallback.some((id) => active.has(id)) ? <Warning text={t("noDefault", { names: covering })} /> : null}
        {steps.length === 0 ? <p className="rounded-xl border border-dashed border-line p-4 text-sm text-muted">{t("empty")}</p> : null}
        <ol className="flex flex-col gap-4">
          {steps.map((step, i) => (
            <li key={i} className="flex flex-col gap-4 rounded-xl border border-line p-4">
              <div className="flex flex-wrap items-end gap-3">
                <Field label={t("name", { number: i + 1 })} className="min-w-0 flex-1 basis-56">
                  {(p) => <Input {...p} value={step.name} maxLength={80} placeholder={t("namePlaceholder")} onChange={(e) => patch(i, { name: e.target.value })} />}
                </Field>
                <div className="flex gap-1">
                  <Button size="sm" variant="ghost" aria-label={t("up")} disabled={i === 0} onClick={() => move(i, -1)} icon={<ArrowUp className="size-4" aria-hidden />} />
                  <Button size="sm" variant="ghost" aria-label={t("down")} disabled={i === steps.length - 1} onClick={() => move(i, 1)} icon={<ArrowDown className="size-4" aria-hidden />} />
                  <Button size="sm" variant="ghost" aria-label={t("remove")} onClick={() => update(steps.filter((_, n) => n !== i))} icon={<Trash2 className="size-4" strokeWidth={1.75} aria-hidden />} />
                </div>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label={t("when")}>
                  {(p) => (
                    <Select {...p} value={step.when} onChange={(e) => patch(i, { when: e.target.value as OfferStepSetting["when"] })}>
                      {WHEN.map((w) => (
                        <option key={w} value={w}>
                          {t(`whens.${w}`)}
                        </option>
                      ))}
                    </Select>
                  )}
                </Field>
                {step.when === "above_amount" ? (
                  <Field label={t("amount")}>
                    {(p) => (
                      <Input
                        {...p}
                        dir="ltr"
                        inputMode="numeric"
                        value={step.amount ? String(Math.round(step.amount / 10)) : ""}
                        onChange={(e) => patch(i, { amount: readToman(e.target.value) * 10 || null })}
                      />
                    )}
                  </Field>
                ) : null}
              </div>
              <People members={members} gone={gone} value={step.approver_ids} label={t("people")} onChange={(ids) => patch(i, { approver_ids: ids })} />
              {step.approver_ids.length > 1 ? (
                <div className="flex items-center justify-between gap-4 text-sm">
                  <span>{t("everyone")}</span>
                  <Switch checked={step.everyone} onChange={(value) => patch(i, { everyone: value })} label={t("everyone")} />
                </div>
              ) : null}
              {step.approver_ids.length && !step.approver_ids.some((id) => active.has(id)) ? <Warning text={t("noActive", { names: covering })} /> : null}
            </li>
          ))}
        </ol>
        <Button
          variant="outline"
          className="self-start"
          disabled={steps.length >= MAX}
          onClick={() => update([...steps, { name: "", approver_ids: [], everyone: false, when: "always", amount: null }])}
          icon={<Plus className="size-4" aria-hidden />}
        >
          {t("add")}
        </Button>
        <SaveBar busy={busy} disabled={!changed || !valid} onSave={() => void save()} />
      </CardBody>
    </Card>
  );
}
