"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Dialog } from "@resana/ui/dialog";
import { EmptyState } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Input, Select } from "@resana/ui/input";
import { formatNumber } from "@resana/ui/jalali";
import { SectionTitle } from "@resana/ui/section-title";
import {
  ClipboardList,
  Gauge,
  ListChecks,
  MessageCircleQuestion,
  Pencil,
  Plus,
  Timer,
  Trash2,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useSave } from "@/components/settings/use-save";
import type { Stage } from "@/lib/types";

const KIT_CATEGORIES = new Set(["screen", "assessment", "interview"]);
const DURATIONS = [15, 30, 45, 60, 75, 90, 120, 150, 180];
const MAX_QUESTIONS = 20;
const MAX_ATTRIBUTES = 10;

export interface Kit {
  duration_min: number;
  questions: string[];
  attributes: { name: string }[];
  version?: number;
}

function kitOf(stage: Stage): Kit | null {
  const raw = stage.kit as Partial<Kit> | null;
  if (!raw) return null;
  return {
    duration_min: Number(raw.duration_min) || 60,
    questions: Array.isArray(raw.questions) ? raw.questions.map(String) : [],
    attributes: Array.isArray(raw.attributes) ? raw.attributes.map((a) => ({ name: String(a?.name ?? "") })) : [],
    version: raw.version,
  };
}

function ListInput({
  label,
  items,
  onChange,
  max,
  placeholder,
  addLabel,
  removeLabel,
}: {
  label: string;
  items: string[];
  onChange: (items: string[]) => void;
  max: number;
  placeholder: string;
  addLabel: string;
  removeLabel: (n: number) => string;
}) {
  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      {items.map((value, i) => (
        <div key={i} className="flex items-center gap-2">
          <span aria-hidden className="w-6 shrink-0 text-center font-latin text-xs font-bold tabular-nums text-muted">
            {i + 1}
          </span>
          <Input aria-label={`${label} ${i + 1}`} value={value} placeholder={placeholder} onChange={(e) => onChange(items.map((x, j) => (j === i ? e.target.value : x)))} />
          <Button size="sm" variant="ghost" aria-label={removeLabel(i + 1)} onClick={() => onChange(items.filter((_, j) => j !== i))} icon={<Trash2 className="size-4" aria-hidden />} />
        </div>
      ))}
      <Button size="sm" variant="soft" className="self-start" disabled={items.length >= max} onClick={() => onChange([...items, ""])} icon={<Plus className="size-4" aria-hidden />}>
        {addLabel}
      </Button>
    </fieldset>
  );
}

function KitDialog({ stage, initial, onClose }: { stage: Stage; initial: Kit; onClose: () => void }) {
  const t = useTranslations("jobKits");
  const common = useTranslations("common");
  const router = useRouter();
  const { busy, run } = useSave();
  const [duration, setDuration] = useState(initial.duration_min);
  const [questions, setQuestions] = useState(initial.questions.length ? initial.questions : [""]);
  const [attributes, setAttributes] = useState(initial.attributes.length ? initial.attributes.map((a) => a.name) : [""]);
  const cleanQuestions = questions.map((q) => q.trim()).filter(Boolean);
  const cleanAttributes = [...new Set(attributes.map((a) => a.trim()).filter(Boolean))];
  const valid = cleanQuestions.length > 0 || cleanAttributes.length > 0;

  async function save() {
    const body = { stage_id: stage.id, duration_min: duration, questions: cleanQuestions, attributes: cleanAttributes.map((name) => ({ name })) };
    const ok = await run(() => api("/v1/interview-kits", { body }), t("saved"));
    if (ok) {
      onClose();
      router.refresh();
    }
  }

  return (
    <Dialog
      open
      onClose={onClose}
      size="lg"
      title={t("editTitle", { stage: stage.name_en || stage.name })}
      description={t("editHint")}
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
      <div className="flex flex-col gap-6">
        <Field label={t("duration")} className="max-w-48">
          {(p) => (
            <Select {...p} value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
              {DURATIONS.map((d) => (
                <option key={d} value={d}>
                  {t("minutes", { count: d })}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <ListInput
          label={t("questions")}
          items={questions}
          onChange={setQuestions}
          max={MAX_QUESTIONS}
          placeholder={t("questionPlaceholder")}
          addLabel={t("addQuestion")}
          removeLabel={(n) => t("removeQuestion", { n })}
        />
        <ListInput
          label={t("attributes")}
          items={attributes}
          onChange={setAttributes}
          max={MAX_ATTRIBUTES}
          placeholder={t("attributePlaceholder")}
          addLabel={t("addAttribute")}
          removeLabel={(n) => t("removeAttribute", { n })}
        />
        <p className="rounded-xl bg-surface-2 p-3 text-xs text-muted">{t("ratingHint")}</p>
      </div>
    </Dialog>
  );
}

function StageKit({ stage, editable, onEdit }: { stage: Stage; editable: boolean; onEdit: (kit: Kit) => void }) {
  const t = useTranslations("jobKits");
  const cats = useTranslations("stageCategory");
  const locale = useLocale() as "fa" | "en";
  const kit = kitOf(stage);
  const name = locale === "en" ? stage.name_en || stage.name : stage.name;
  return (
    <Card>
      <CardHeader
        title={name}
        description={
          kit ? (
            <span className="inline-flex flex-wrap items-center gap-3">
              <span className="inline-flex items-center gap-1">
                <Timer className="size-3.5" aria-hidden />
                {t("minutes", { count: kit.duration_min })}
              </span>
              {kit.version ? <span>{t("version", { version: kit.version })}</span> : null}
            </span>
          ) : (
            t("noKit")
          )
        }
        icon={<ClipboardList className="size-5" strokeWidth={1.75} aria-hidden />}
        action={
          <span className="flex items-center gap-2">
            <Badge tone="neutral">{cats(stage.category)}</Badge>
            {editable ? (
              <Button
                size="sm"
                variant={kit ? "ghost" : "primary"}
                aria-label={kit ? t("editNamed", { stage: name }) : undefined}
                onClick={() => onEdit(kit ?? { duration_min: 60, questions: [], attributes: [] })}
                icon={kit ? <Pencil className="size-4" aria-hidden /> : <Plus className="size-4" aria-hidden />}
              >
                {kit ? null : t("create")}
              </Button>
            ) : null}
          </span>
        }
      />
      {kit ? (
        <CardBody className="grid gap-6 md:grid-cols-[1.4fr_1fr]">
          <section>
            <h3 className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted">
              <MessageCircleQuestion className="size-3.5" aria-hidden />
              {t("questionsCount", { count: kit.questions.length })}
            </h3>
            {kit.questions.length ? (
              <ol className="flex flex-col gap-2 text-sm">
                {kit.questions.map((q, i) => (
                  <li key={i} className="flex gap-3">
                    <span aria-hidden className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-accent/10 font-latin text-[0.6875rem] font-bold text-accent">
                      {formatNumber(i + 1, locale)}
                    </span>
                    <span dir="auto">{q}</span>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-sm text-muted">{t("noQuestions")}</p>
            )}
          </section>
          <section>
            <h3 className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted">
              <Gauge className="size-3.5" aria-hidden />
              {t("attributesCount", { count: kit.attributes.length })}
            </h3>
            {kit.attributes.length ? (
              <ul className="flex flex-wrap gap-1.5">
                {kit.attributes.map((a) => (
                  <li key={a.name} dir="auto" className="rounded-full border border-line bg-surface-2 px-3 py-1 text-xs font-medium">
                    {a.name}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{t("noAttributes")}</p>
            )}
          </section>
        </CardBody>
      ) : null}
    </Card>
  );
}

export function KitsEditor({ stages, editable }: { stages: Stage[]; editable: boolean }) {
  const t = useTranslations("jobKits");
  const [editing, setEditing] = useState<{ stage: Stage; kit: Kit } | null>(null);
  const relevant = stages.filter((s) => KIT_CATEGORIES.has(s.category) || s.kit);
  const withKit = relevant.filter((s) => s.kit).length;
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-4 surface-card p-5">
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-accent/10 text-accent">
            <ListChecks className="size-5" strokeWidth={1.75} aria-hidden />
          </span>
          <div>
            <SectionTitle icon={false} className="font-bold">{t("heading")}</SectionTitle>
            <p className="mt-1 max-w-2xl text-sm text-muted">{t("description")}</p>
          </div>
        </div>
        <Badge tone={withKit === relevant.length && relevant.length > 0 ? "success" : "copper"}>{t("coverage", { done: withKit, total: relevant.length })}</Badge>
      </div>
      {relevant.length === 0 ? (
        <EmptyState art="document" title={t("emptyTitle")} description={t("emptyHint")} className="py-12" />
      ) : (
        relevant.map((stage) => <StageKit key={stage.id} stage={stage} editable={editable} onEdit={(kit) => setEditing({ stage, kit })} />)
      )}
      {editing ? <KitDialog stage={editing.stage} initial={editing.kit} onClose={() => setEditing(null)} /> : null}
    </div>
  );
}
