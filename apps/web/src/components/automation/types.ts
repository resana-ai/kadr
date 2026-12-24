export const TRIGGERS = ["stage_entered", "application_received", "screening_done", "time_in_stage", "interview_finished", "offer_waiting"] as const;
export type Trigger = (typeof TRIGGERS)[number];

export const FIXED_FIELDS = ["source", "city", "tag", "band", "locale", "knockout", "reviewed", "resume"] as const;
export const YES_NO_FIELDS: readonly string[] = ["knockout", "reviewed", "resume"];
export const SOURCES = ["careers", "resana", "referral", "board", "email", "upload", "csv", "zip", "quick_add", "manual", "transfer", "import"] as const;
export const BANDS = ["A", "B", "C", "insufficient"] as const;
export const ACTIONS = ["send_message", "invite_to_schedule", "notify_team", "add_tag", "assign_owner", "ask_review", "move_to_stage"] as const;
export type ActionType = (typeof ACTIONS)[number];
export const MESSAGE_KINDS = ["ack", "reviewing", "invite", "reminder", "followup", "custom"] as const;

export interface Condition {
  field: string;
  op: string;
  value: string | number | boolean | string[] | null;
}

export interface RuleAction {
  type: ActionType;
  template_kind?: string | null;
  channels?: string[];
  subject?: string | null;
  body?: string | null;
  to?: string;
  note?: string | null;
  tag?: string;
  user_id?: string;
  stage_id?: string;
}

export interface RuleSpec {
  name: string;
  trigger: Trigger;
  stage_id: string | null;
  job_id: string | null;
  after_hours: number | null;
  match: "all" | "any";
  conditions: Condition[];
  actions: RuleAction[];
  approval: boolean;
  include_existing: boolean;
  enabled: boolean;
  sentence: string | null;
}

export interface AutomationRule extends RuleSpec {
  id: string;
  runs: number;
  last_run_at: string | null;
}

export interface FieldOption {
  key: string;
  label: string;
  label_en: string | null;
  kind: "text" | "number" | "yes_no" | "date" | "choice";
  options: string[];
}

export interface RuleOptions {
  stages: { id: string; name: string; name_en: string | null; category: string; pipeline: string; pipeline_id: string }[];
  fields: FieldOption[];
  members: { user_id: string; name: string }[];
  tags: string[];
}

export interface Check {
  field: string;
  ok: boolean;
}

export interface TryResult {
  days: number;
  examined: number;
  matched: number;
  people: number;
  messages: number;
  blocked_by: Record<string, number>;
  sample: { application_id: string; job_id: string; name: string; job_title: string; job_title_en: string | null; at: string; matched: boolean; checks: Check[] }[];
  preview: { action?: string; channel?: string; subject?: string | null; body?: string | null }[];
}

export interface RuleRun {
  id: string;
  rule_id: string;
  rule_name: string | null;
  application_id: string;
  job_id: string;
  name: string;
  job_title: string;
  job_title_en: string | null;
  status: string;
  results: Record<string, unknown>[];
  error: string | null;
  at: string;
}

export function emptyRule(jobId: string | null): RuleSpec {
  return {
    name: "",
    trigger: "stage_entered",
    stage_id: null,
    job_id: jobId,
    after_hours: null,
    match: "all",
    conditions: [],
    actions: [{ type: "send_message", template_kind: "reviewing", channels: ["email"] }],
    approval: false,
    include_existing: false,
    enabled: true,
    sentence: null,
  };
}

export function specOf(rule: RuleSpec): RuleSpec {
  return {
    name: rule.name,
    trigger: rule.trigger,
    stage_id: rule.stage_id,
    job_id: rule.job_id,
    after_hours: rule.after_hours,
    match: rule.match,
    conditions: rule.conditions,
    actions: rule.actions,
    approval: rule.approval,
    include_existing: rule.include_existing,
    enabled: rule.enabled,
    sentence: rule.sentence,
  };
}

export function fieldLabel(field: { label: string; label_en: string | null }, locale: string): string {
  return locale === "fa" ? field.label : (field.label_en ?? field.label);
}
