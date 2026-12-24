"use client";

import { Button } from "@resana/ui/button";
import { Input, Select } from "@resana/ui/input";
import { Plus, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { BANDS, type Condition, FIXED_FIELDS, type FieldOption, fieldLabel, SOURCES, YES_NO_FIELDS } from "./types";

function opsFor(field: string, kind: string | undefined): string[] {
  if (YES_NO_FIELDS.includes(field) || kind === "yes_no") return ["is"];
  if (kind === "number") return ["is", "at_least", "at_most", "empty", "not_empty"];
  if (kind === "text" || field === "city") return ["is", "is_not", "contains", "empty", "not_empty"];
  if (kind === "date" || field === "tag") return ["is", "is_not", "empty", "not_empty"];
  if (kind === "choice") return ["is", "is_not", "empty", "not_empty"];
  return ["is", "is_not"];
}

function firstValue(field: string, kind: string | undefined, options: string[]): Condition["value"] {
  if (YES_NO_FIELDS.includes(field) || kind === "yes_no") return true;
  if (field === "source") return SOURCES[0];
  if (field === "band") return BANDS[0];
  if (field === "locale") return "fa";
  return options[0] ?? "";
}

export function ConditionRows({
  conditions,
  match,
  fields,
  tags = [],
  onChange,
}: {
  conditions: Condition[];
  match: "all" | "any";
  fields: FieldOption[];
  tags?: string[];
  onChange: (next: { conditions: Condition[]; match: "all" | "any" }) => void;
}) {
  const t = useTranslations("conditions");
  const common = useTranslations("common");
  const locale = useLocale();
  const known = new Map(fields.map((f) => [f.key, f]));
  const set = (index: number, next: Condition) => onChange({ match, conditions: conditions.map((c, i) => (i === index ? next : c)) });

  function choices(condition: Condition): { value: string; label: string }[] | null {
    const kind = known.get(condition.field)?.kind;
    if (YES_NO_FIELDS.includes(condition.field) || kind === "yes_no")
      return [
        { value: "true", label: common("yes") },
        { value: "false", label: common("no") },
      ];
    if (condition.field === "source") return SOURCES.map((s) => ({ value: s, label: t(`sources.${s}`) }));
    if (condition.field === "band") return BANDS.map((b) => ({ value: b, label: t(`bands.${b}`) }));
    if (condition.field === "locale") return ["fa", "en"].map((l) => ({ value: l, label: t(`locales.${l}`) }));
    if (kind === "choice") return (known.get(condition.field)?.options ?? []).map((o) => ({ value: o, label: o }));
    return null;
  }

  return (
    <div className="flex flex-col gap-2">
      {conditions.length > 1 ? (
        <Select aria-label={t("match")} value={match} onChange={(e) => onChange({ conditions, match: e.target.value as "all" | "any" })} className="h-9 w-auto self-start">
          <option value="all">{t("all")}</option>
          <option value="any">{t("any")}</option>
        </Select>
      ) : null}
      {conditions.map((condition, index) => {
        const kind = known.get(condition.field)?.kind;
        const list = choices(condition);
        const bare = condition.op === "empty" || condition.op === "not_empty";
        const many = Array.isArray(condition.value);
        return (
          <div key={index} className="grid grid-cols-[1fr_auto] gap-2 rounded-xl border border-line p-2 sm:grid-cols-[1.2fr_1fr_1.4fr_auto]">
            <Select
              aria-label={t("field")}
              value={condition.field}
              className="h-9"
              onChange={(e) => {
                const field = e.target.value;
                const next = known.get(field);
                set(index, { field, op: opsFor(field, next?.kind)[0] ?? "is", value: firstValue(field, next?.kind, next?.options ?? []) });
              }}
            >
              {FIXED_FIELDS.map((f) => (
                <option key={f} value={f}>
                  {t(`fields.${f}`)}
                </option>
              ))}
              {fields.map((f) => (
                <option key={f.key} value={f.key}>
                  {fieldLabel(f, locale)}
                </option>
              ))}
            </Select>
            <Select aria-label={t("comparison")} value={condition.op} className="order-3 h-9 sm:order-none" onChange={(e) => set(index, { ...condition, op: e.target.value })}>
              {opsFor(condition.field, kind).map((op) => (
                <option key={op} value={op}>
                  {t(`ops.${op}`)}
                </option>
              ))}
            </Select>
            {bare ? (
              <span className="hidden sm:block" />
            ) : list ? (
              <Select
                aria-label={t("value")}
                className="order-4 h-9 sm:order-none"
                value={String(many ? (condition.value as string[])[0] : condition.value)}
                onChange={(e) => set(index, { ...condition, value: kind === "yes_no" || YES_NO_FIELDS.includes(condition.field) ? e.target.value === "true" : e.target.value })}
              >
                {list.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            ) : (
              <Input
                aria-label={t("value")}
                className="order-4 h-9 sm:order-none"
                type={kind === "number" ? "number" : kind === "date" ? "date" : "text"}
                list={condition.field === "tag" ? "known-tags" : undefined}
                value={many ? (condition.value as string[]).join(", ") : String(condition.value ?? "")}
                onChange={(e) => set(index, { ...condition, value: kind === "number" && e.target.value !== "" ? Number(e.target.value) : e.target.value })}
              />
            )}
            <Button
              size="sm"
              variant="ghost"
              className="order-2 sm:order-none"
              aria-label={t("remove")}
              onClick={() => onChange({ match, conditions: conditions.filter((_, i) => i !== index) })}
              icon={<X className="size-4" aria-hidden />}
            />
          </div>
        );
      })}
      <datalist id="known-tags">
        {tags.map((tag) => (
          <option key={tag} value={tag} />
        ))}
      </datalist>
      {conditions.length < 10 ? (
        <Button
          size="sm"
          variant="ghost"
          className="self-start"
          onClick={() => onChange({ match, conditions: [...conditions, { field: "source", op: "is", value: SOURCES[0] }] })}
          icon={<Plus className="size-4" aria-hidden />}
        >
          {t("add")}
        </Button>
      ) : null}
    </div>
  );
}
