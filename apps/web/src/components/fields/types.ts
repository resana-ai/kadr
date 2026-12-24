export const KINDS = ["text", "number", "yes_no", "date", "choice"] as const;

export interface FieldDraft {
  label: string;
  label_en: string | null;
  kind: (typeof KINDS)[number];
  options: string[];
  hint: string | null;
  from_resume: boolean;
  active: boolean;
}

export interface CustomField extends FieldDraft {
  id: string;
  key: string;
  job_id: string | null;
}

export type FieldValue = string | number | boolean | null;

export interface ApplicationField {
  field: CustomField;
  value: FieldValue;
  status: "empty" | "proposed" | "confirmed" | "not_found" | "dismissed";
  source: string | null;
  quote: string | null;
  page: number | null;
}

export interface ProposedValue {
  application_id: string;
  job_id: string;
  name: string;
  job_title: string;
  job_title_en: string | null;
  field: CustomField;
  value: FieldValue;
  quote: string | null;
  page: number | null;
}
