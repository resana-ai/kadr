"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Input, Select, Switch, Textarea } from "@resana/ui/input";
import {
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ClipboardList,
  EyeOff,
  GitBranch,
  Plus,
  Timer,
  Trash2,
  X,
} from "lucide-react";
import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useSave } from "./use-save";

const CATEGORIES = ["applied", "screen", "assessment", "interview", "offer", "hired", "rejected"] as const;
const REQUIRED = new Set(["applied", "hired", "rejected"]);
const TONE: Record<string, string> = {
  applied: "bg-ink-400",
  screen: "bg-sky",
  assessment: "bg-violet",
  interview: "bg-copper",
  offer: "bg-success",
  hired: "bg-success-700",
  rejected: "bg-red-copper",
};

interface Kit {
  duration_min?: number;
  questions?: string[];
  attributes?: { name: string }[];
}

export interface PipelineStage {
  id?: string | null;
  name: string;
  name_en?: string | null;
  category: (typeof CATEGORIES)[number];
  sla_hours?: number | null;
  anonymous?: boolean;
  kit?: Kit | null;
  application_count?: number;
}

export interface PipelineTemplate {
  id: string;
  name: string;
  version: number;
  stages: PipelineStage[];
}

function KitEditor({ kit, onChange }: { kit: Kit; onChange: (kit: Kit) => void }) {
  const t = useTranslations("settings.pipelines");
  const questions = kit.questions ?? [];
  const attributes = kit.attributes ?? [];
  return (
    <div className="grid gap-4 rounded-xl bg-surface-2 p-4 sm:grid-cols-2">
      <label className="flex flex-col gap-1.5 text-sm sm:col-span-2 sm:max-w-48">
        <span className="font-medium">{t("kitDuration")}</span>
        <Input type="number" min={15} max={240} step={15} value={kit.duration_min ?? 60} onChange={(e) => onChange({ ...kit, duration_min: Number(e.target.value) || 60 })} />
      </label>
      <label className="flex flex-col gap-1.5 text-sm">
        <span className="font-medium">{t("kitQuestions")}</span>
        <Textarea rows={5} value={questions.join("\n")} onChange={(e) => onChange({ ...kit, questions: e.target.value.split("\n") })} placeholder={t("kitQuestionsHint")} />
      </label>
      <label className="flex flex-col gap-1.5 text-sm">
        <span className="font-medium">{t("kitAttributes")}</span>
        <Textarea
          rows={5}
          value={attributes.map((a) => a.name).join("\n")}
          onChange={(e) => onChange({ ...kit, attributes: e.target.value.split("\n").map((name) => ({ name })) })}
          placeholder={t("kitAttributesHint")}
        />
      </label>
    </div>
  );
}

function PipelineEditor({ pipeline, canEdit }: { pipeline: PipelineTemplate; canEdit: boolean }) {
  const t = useTranslations("settings.pipelines");
  const cats = useTranslations("stageCategory");
  const router = useRouter();
  const { busy, run } = useSave();
  const [name, setName] = useState(pipeline.name);
  const [stages, setStages] = useState<PipelineStage[]>(pipeline.stages);
  const [open, setOpen] = useState<number | null>(null);
  const [target, setTarget] = useState("");
  const dirty = useMemo(() => name !== pipeline.name || JSON.stringify(stages) !== JSON.stringify(pipeline.stages), [name, stages, pipeline]);
  const removedWithApps = pipeline.stages.filter((s) => s.id && (s.application_count ?? 0) > 0 && !stages.some((x) => x.id === s.id));
  const missing = [...REQUIRED].filter((c) => !stages.some((s) => s.category === c));
  const problem = missing.length
    ? t("needs", { categories: missing.map((c) => cats(c)).join(", ") })
    : stages.length < 3
      ? t("tooFew")
      : stages.some((s) => !s.name.trim())
        ? t("unnamed")
        : removedWithApps.length && !target
          ? t("chooseTarget")
          : null;

  function update(index: number, patch: Partial<PipelineStage>) {
    setStages((all) => all.map((s, i) => (i === index ? { ...s, ...patch } : s)));
  }

  function move(index: number, delta: number) {
    setStages((all) => {
      const next = [...all];
      const [item] = next.splice(index, 1);
      if (item) next.splice(index + delta, 0, item);
      return next;
    });
  }

  async function save() {
    const body = {
      name: name.trim() || pipeline.name,
      stages: stages.map((s) => ({
        id: s.id ?? null,
        name: s.name.trim(),
        name_en: s.name_en?.trim() || null,
        category: s.category,
        sla_hours: s.sla_hours || null,
        anonymous: s.anonymous ?? null,
        kit: s.kit
          ? {
              duration_min: s.kit.duration_min ?? 60,
              questions: (s.kit.questions ?? []).map((q) => q.trim()).filter(Boolean),
              attributes: (s.kit.attributes ?? []).filter((a) => a.name.trim()).map((a) => ({ name: a.name.trim() })),
            }
          : null,
        move_applications_to: removedWithApps.length ? target : null,
      })),
    };
    const ok = await run(() => api(`/v1/pipelines/${pipeline.id}`, { method: "PUT", body, headers: { "If-Match": `"${pipeline.version}"` } }));
    if (ok) router.refresh();
  }

  return (
    <Card>
      <CardHeader
        title={
          canEdit ? (
            <Input aria-label={t("name")} value={name} onChange={(e) => setName(e.target.value)} className="h-9 max-w-xs font-bold" />
          ) : (
            pipeline.name
          )
        }
        description={t("stagesCount", { count: stages.length })}
        icon={<GitBranch className="size-5" strokeWidth={1.75} aria-hidden />}
      />
      <div className="flex gap-1 overflow-x-auto px-5 pt-4" aria-hidden>
        {stages.map((s, i) => (
          <span key={s.id ?? `n${i}`} className={cn("h-1.5 min-w-6 flex-1 rounded-full", TONE[s.category])} />
        ))}
      </div>
      <ol className="flex flex-col gap-2 p-5">
        {stages.map((s, i) => (
          <li key={s.id ?? `new-${i}`} className="rounded-xl border border-line">
            <div className="grid gap-3 p-3 xl:grid-cols-[minmax(0,1fr)_auto] xl:items-center">
              <div className="flex min-w-0 items-center gap-2">
                <span className={cn("size-2.5 shrink-0 rounded-full", TONE[s.category])} aria-hidden />
                <Input aria-label={t("stageName", { n: i + 1 })} value={s.name} disabled={!canEdit} onChange={(e) => update(i, { name: e.target.value })} className="h-9 min-w-0" />
                <Input aria-label={t("stageNameEn", { n: i + 1 })} value={s.name_en ?? ""} placeholder={t("englishName")} disabled={!canEdit} onChange={(e) => update(i, { name_en: e.target.value })} className="h-9 min-w-0" dir="ltr" />
              </div>
              <div className="flex flex-wrap items-center gap-2 ps-4.5 xl:ps-0">
                <Select aria-label={t("category")} value={s.category} disabled={!canEdit} onChange={(e) => update(i, { category: e.target.value as PipelineStage["category"] })} className="h-9 w-36">
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {cats(c)}
                    </option>
                  ))}
                </Select>
                <label className="flex items-center gap-1.5 text-xs text-muted" title={t("slaDays")}>
                  <Timer className="size-3.5 shrink-0" aria-hidden />
                  <Input
                    type="number"
                    min={1}
                    max={60}
                    value={s.sla_hours ? Math.round(s.sla_hours / 24) : ""}
                    placeholder="—"
                    disabled={!canEdit || s.category === "hired" || s.category === "rejected"}
                    onChange={(e) => update(i, { sla_hours: e.target.value ? Number(e.target.value) * 24 : null })}
                    className="h-9 w-16 px-2 text-center"
                    aria-label={t("slaDays")}
                  />
                  {t("days")}
                </label>
                {(s.application_count ?? 0) > 0 ? <Badge tone="neutral">{t("apps", { count: s.application_count ?? 0 })}</Badge> : null}
                {s.anonymous ? <EyeOff className="size-4 text-accent" aria-label={t("anonymous")} /> : null}
                {s.kit ? <ClipboardList className="size-4 text-accent" aria-label={t("kit")} /> : null}
                <span className="ms-auto flex items-center gap-0.5">
                  <Button size="sm" variant="ghost" aria-label={t("details")} aria-expanded={open === i} onClick={() => setOpen(open === i ? null : i)} icon={<ChevronDown className={cn("size-4 transition-transform", open === i && "rotate-180")} aria-hidden />} />
                  {canEdit ? (
                    <>
                      <Button size="sm" variant="ghost" aria-label={t("up")} disabled={i === 0} onClick={() => move(i, -1)} icon={<ArrowUp className="size-4" aria-hidden />} />
                      <Button size="sm" variant="ghost" aria-label={t("down")} disabled={i === stages.length - 1} onClick={() => move(i, 1)} icon={<ArrowDown className="size-4" aria-hidden />} />
                      <Button
                        size="sm"
                        variant="ghost"
                        aria-label={t("remove")}
                        className="text-danger-700 dark:text-red-copper"
                        onClick={() => setStages((all) => all.filter((_, j) => j !== i))}
                        icon={<Trash2 className="size-4" aria-hidden />}
                      />
                    </>
                  ) : null}
                </span>
              </div>
            </div>
            {open === i ? (
              <div className="flex flex-col gap-4 border-t border-line p-4">
                <div className="flex items-start justify-between gap-4">
                  <span>
                    <span className="block text-sm font-semibold">{t("anonymous")}</span>
                    <span className="block text-xs text-muted">{t("anonymousHint")}</span>
                  </span>
                  <Switch checked={Boolean(s.anonymous)} disabled={!canEdit} onChange={(on) => update(i, { anonymous: on })} label={t("anonymous")} />
                </div>
                {s.category === "interview" || s.category === "assessment" ? (
                  s.kit ? (
                    <div className="flex flex-col gap-2">
                      <p className="flex items-center gap-2 text-sm font-semibold">
                        <ClipboardList className="size-4 text-accent" aria-hidden />
                        {t("kit")}
                      </p>
                      <KitEditor kit={s.kit} onChange={(kit) => update(i, { kit })} />
                      {canEdit ? (
                        <Button size="sm" variant="ghost" className="self-start" onClick={() => update(i, { kit: null })}><Trash2 aria-hidden />
                          {t("removeKit")}
                        </Button>
                      ) : null}
                    </div>
                  ) : canEdit ? (
                    <Button size="sm" variant="soft" className="self-start" onClick={() => update(i, { kit: { duration_min: 60, questions: [""], attributes: [{ name: "" }] } })} icon={<ClipboardList className="size-4" aria-hidden />}>
                      {t("addKit")}
                    </Button>
                  ) : null
                ) : null}
              </div>
            ) : null}
          </li>
        ))}
      </ol>
      {canEdit ? (
        <CardBody className="flex flex-col gap-4 border-t border-line">
          <Button
            size="sm"
            variant="outline"
            className="self-start"
            disabled={stages.length >= 15}
            onClick={() => {
              const at = Math.max(stages.findIndex((s) => s.category === "hired"), 0);
              setStages((all) => [...all.slice(0, at), { name: "", name_en: "", category: "interview" }, ...all.slice(at)]);
            }}
            icon={<Plus className="size-4" aria-hidden />}
          >
            {t("addStage")}
          </Button>
          {removedWithApps.length ? (
            <label className="flex flex-col gap-1.5 rounded-xl border border-copper/30 bg-copper/5 p-3 text-sm">
              <span className="font-medium">{t("moveApps", { count: removedWithApps.reduce((n, s) => n + (s.application_count ?? 0), 0) })}</span>
              <Select value={target} onChange={(e) => setTarget(e.target.value)} className="h-9">
                <option value="">{t("chooseStage")}</option>
                {stages
                  .filter((s) => s.id && !["hired", "rejected"].includes(s.category))
                  .map((s) => (
                    <option key={s.id ?? ""} value={s.id ?? ""}>
                      {s.name}
                    </option>
                  ))}
              </Select>
            </label>
          ) : null}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className={cn("text-sm", problem ? "text-danger-700 dark:text-red-copper" : "text-muted")}>{problem ?? (dirty ? t("unsaved") : t("hint"))}</p>
            <div className="flex gap-2">
              <Button
                variant="ghost"
                disabled={!dirty || busy}
                onClick={() => {
                  setName(pipeline.name);
                  setStages(pipeline.stages);
                }}
              ><X aria-hidden />
                {t("discard")}
              </Button>
              <Button variant="primary" loading={busy} disabled={!dirty || Boolean(problem)} onClick={save}>
                {t("save")}
              </Button>
            </div>
          </div>
        </CardBody>
      ) : null}
    </Card>
  );
}

export function PipelinesSettings({ pipelines, canEdit }: { pipelines: PipelineTemplate[]; canEdit: boolean }) {
  const t = useTranslations("settings.pipelines");
  const router = useRouter();
  const { busy, run } = useSave();
  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-2xl text-sm text-muted">{t("intro")}</p>
        {canEdit ? (
          <Button
            variant="outline"
            loading={busy}
            icon={<Plus className="size-4" aria-hidden />}
            onClick={async () => {
              const first = pipelines[0];
              const stages = (first?.stages ?? []).map((s) => ({ name: s.name, name_en: s.name_en ?? null, category: s.category, sla_hours: s.sla_hours ?? null }));
              const ok = await run(() => api("/v1/pipelines", { body: { name: t("newName"), stages } }), t("created"));
              if (ok) router.refresh();
            }}
          >
            {t("new")}
          </Button>
        ) : null}
      </div>
      {pipelines.map((p) => (
        <PipelineEditor key={`${p.id}-${p.version}`} pipeline={p} canEdit={canEdit} />
      ))}
    </div>
  );
}
