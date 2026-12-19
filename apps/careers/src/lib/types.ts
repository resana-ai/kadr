export type Locale = "fa" | "en";

export type Localized = string | { fa?: string | null; en?: string | null } | null | undefined;

export interface Money {
  amount: number;
  currency: string;
}

export interface Salary {
  min: Money | null;
  max: Money | null;
  period: string | null;
}

export interface SiteConfig {
  theme?: { accent?: string | null; logo_url?: string | null; mode?: "light" | "dark" | null };
  headline?: Localized;
  intro?: Localized;
  benefits?: Localized[];
  team?: { name: string; role?: Localized; photo_url?: string | null }[];
  faq?: { q: Localized; a: Localized }[];
  sections?: string[];
}

export interface Site {
  slug: string;
  org: { name: string; name_en: string | null; logo_url: string | null; verified: boolean };
  config: SiteConfig;
  published_version: number;
  custom_domain: string | null;
}

export interface JobCard {
  id: string;
  slug: string;
  title: string;
  title_en: string | null;
  department: string | null;
  city: string | null;
  remote_type: "onsite" | "hybrid" | "remote" | null;
  employment_type: string | null;
  published_at: string | null;
  accepting: boolean;
  salary: Salary | null;
}

export interface JobList {
  items: JobCard[];
  facets: { cities: string[]; departments: string[]; employment_types: string[] };
  total: number;
}

export type FieldKey = "name" | "phone" | "email" | "resume" | "cover_letter" | "city" | "linkedin" | "portfolio";

export interface FormField {
  key: FieldKey;
  required?: boolean;
}

export interface FormQuestion {
  id: string;
  type: "text" | "choice" | "yes_no" | "number" | "file";
  label_fa: string;
  label_en?: string | null;
  options?: string[] | null;
  required?: boolean;
}

export interface PublicJob extends JobCard {
  description_fa: string;
  description_en: string | null;
  headcount: number | null;
  status: "open" | "paused" | "closed";
  org: { name: string; name_en: string | null; logo_url: string | null; verified: boolean };
  resana_url: string | null;
  form: { fields: FormField[]; questions: FormQuestion[]; self_id_enabled: boolean };
  other_jobs: JobCard[];
  url: string;
  json_ld: Record<string, unknown> | null;
}

export interface UploadTicket {
  upload_id: string;
  upload_url: string;
  expires_at: string;
  part_size?: number | null;
}

export interface WorkChallenge {
  mode: "work";
  token: string;
  difficulty: number;
  expires_at: number;
}

export interface TextChallenge {
  mode: "text";
  token: string;
  question: string;
  expires_at: number;
}

export type PortalStep = "received" | "reviewing" | "interview" | "offer" | "result";

export interface PortalInterview {
  id: string;
  kind: string;
  status: "proposed" | "scheduled";
  starts_at: string | null;
  label: string | null;
  meeting_url: string | null;
  location: { name: string; address: string | null; map_url: string | null } | null;
  can_reschedule: boolean;
  reschedules_left: number;
}

export interface PortalStatus {
  application_id: string;
  org: { name: string; logo_url: string | null };
  locale: Locale;
  job: { title: string; slug: string };
  candidate: { first_name: string };
  status: PortalStep;
  steps: PortalStep[];
  step_index: number;
  outcome: "hired" | "not_selected" | "withdrawn" | null;
  applied_at: string;
  interviews: PortalInterview[];
  offer: { id: string; status: string; expires_at: string } | null;
  review_request: { status: string; due_at: string | null; outcome: string | null } | null;
  can_request_review: boolean;
  can_withdraw: boolean;
  ai_notice: string;
  self_id_open: boolean;
}

export interface Slot {
  id: string;
  start: string;
  end: string;
  label: string;
}

export interface Scheduling {
  interview: { id: string; kind: string; duration_min: number; link_id: string } | null;
  expires_at?: string;
  expired?: boolean;
  slots: Slot[];
  timezone?: string;
}

export interface PortalOffer {
  id: string;
  status: "sent" | "accepted" | "declined" | "expired" | "withdrawn";
  html: string | null;
  document_url: string | null;
  doc_hash: string | null;
  salary: Money;
  start_date: string | null;
  expires_at: string;
  expires_label: string;
  otp_destination: string | null;
  decline_reasons: { code: string; label: string }[];
}

export interface Problem {
  type?: string;
  title?: string;
  status: number;
  detail?: string;
  code?: string;
}
