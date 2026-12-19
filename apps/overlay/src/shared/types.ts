export interface ProviderMeta {
  name: string;
  name_fa: string;
  kind: "job_board" | "network" | "messenger";
  hosts: string[];
  locale: "fa" | "en";
  profiles?: boolean;
  messages?: boolean;
}

export interface Adapters {
  version: number;
  providers: Record<string, ProviderMeta>;
  fields: Record<string, string[]>;
  choices: Record<string, Record<string, string[]>>;
  submit: string[];
  remove: string[];
  confirm: string[];
  sign_in: string[];
  next: string[];
  entry: string[];
  job_category: string[];
  sites?: Record<string, Record<string, string>>;
}

export interface JobSalary {
  min?: number | null;
  max?: number | null;
  currency?: string;
  period?: string;
}

export interface JobPayload {
  id?: string;
  title: string;
  description: string;
  requirements?: string[];
  city?: string | null;
  employment_type?: string | null;
  remote_type?: string | null;
  seniority?: string | null;
  category?: string | null;
  skills?: string[];
  salary?: JobSalary | null;
  headcount?: number | null;
  apply_url?: string | null;
  company?: string | null;
  locale?: "fa" | "en";
}

export type TaskKind = "publish_job" | "remove_job" | "sync_applicants" | "capture_profile" | "send_message" | "fill_form";

export interface Task {
  id: string;
  product: string;
  provider: string;
  kind: TaskKind;
  ref: string | null;
  title: string;
  status: string;
  attempts: number;
  attention: { code: string; message: string } | null;
  payload?: Record<string, unknown>;
}

export interface FilledField {
  field: string;
  label: string;
  how: string;
}

export interface FillReport {
  filled: FilledField[];
  skipped: { field: string; reason: string }[];
  requiredEmpty: string[];
  confident: boolean;
}

export interface Experience {
  title: string;
  company?: string;
  from?: string;
  to?: string;
}

export interface Profile {
  name: string;
  headline?: string;
  location?: string;
  summary?: string;
  emails: string[];
  phones: string[];
  links: string[];
  skills: string[];
  experience: Experience[];
  avatar?: string;
  source: { provider: string; url: string };
}

export interface Applicant {
  name: string;
  email?: string;
  phone?: string;
  profile_url?: string;
  resume_url?: string;
  applied_at?: string;
  note?: string;
  external_id?: string;
  resume_file_id?: string;
  resume_name?: string;
  resume_type?: string;
}

export interface ProductInfo {
  id: string;
  name: string;
  name_fa: string;
  app_url: string | null;
  tools: string[];
}

export interface Me {
  device: { id: string; name: string; online: boolean };
  user: { id: string; name: string; locale: string };
  org: { id: string; name: string; role: string | null };
  products: ProductInfo[];
  sites: Record<string, Record<string, string>>;
  adapters_version: number;
}

export interface ToolOutcome {
  status: string;
  class?: string;
  data?: unknown;
  approval_id?: string | null;
}

export interface AssistAnswer {
  task: string;
  headline: string;
  points: { text: string; tone: "neutral" | "good" | "warn" | "risk" }[];
  label: { value: string; confidence: number; rationale: string } | null;
  actions: { label: string; prompt: string }[];
  draft: string | null;
  source: "model" | "rules";
}

export type Outcome = "done" | "failed" | "attention";

export interface TaskResult {
  outcome: Outcome;
  result?: Record<string, unknown>;
  error?: string;
  error_code?: string;
  retryable?: boolean;
}

export type PageKind = "post_job" | "applicants" | "profile" | "sign_in" | "compose" | "person_form" | "unknown";
