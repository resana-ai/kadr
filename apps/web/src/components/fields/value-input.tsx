"use client";

import { Input, Select } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import type { CustomField } from "./types";

export function ValueInput({ field, value, label, onChange }: { field: CustomField; value: string; label: string; onChange: (value: string) => void }) {
  const common = useTranslations("common");
  if (field.kind === "yes_no" || field.kind === "choice")
    return (
      <Select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)} className="h-9">
        <option value="">—</option>
        {(field.kind === "choice" ? field.options : ["yes", "no"]).map((o) => (
          <option key={o} value={o}>
            {field.kind === "choice" ? o : common(o)}
          </option>
        ))}
      </Select>
    );
  return <Input aria-label={label} dir="auto" type={field.kind === "date" ? "date" : "text"} inputMode={field.kind === "number" ? "decimal" : undefined} value={value} onChange={(e) => onChange(e.target.value)} className="h-9" />;
}
