import type { components } from "./api/schema";

type Schemas = components["schemas"];

export type Job = Required<Schemas["JobOut"]>;
export type Pipeline = Required<Schemas["PipelineOut"]>;
export type Stage = Required<Schemas["StageOut"]>;
export type Application = Required<Schemas["ApplicationOut"]>;
export type AiDraft = Required<Schemas["AiDraftOut"]>;
export type InclusiveFlag = Required<Schemas["InclusiveFlag"]>;
export type Criterion = Schemas["CriterionOut"];
export type Knockout = Schemas["KnockoutOut"];

export type Band = "A" | "B" | "C" | "insufficient";

export interface JobCounts {
  total: number;
  new: number;
  needs_review: number;
  active: number;
  hired: number;
}

export interface ChannelSummary {
  id: string;
  channel: string;
  label: string;
  mode: string;
  status: string;
  applies: number;
}

export interface JobListItem {
  id: string;
  title: string;
  status: string;
  department: string | null;
  location: string | null;
  city: string | null;
  remote_type: string;
  employment_type: string;
  headcount: number;
  hired_count: number;
  counts: JobCounts;
  channels: ChannelSummary[];
  owner_id: string;
  updated_at: string;
  created_at: string;
  published_at: string | null;
}

export interface Card {
  id: string;
  candidate_id: string;
  display_name: string;
  anonymized: boolean;
  stage_id: string;
  status: string;
  band: Band | null;
  screening_status: string;
  needs_review: boolean;
  knockout_flags: { question?: string; label?: string }[];
  source: { type: string; channel: string | null; posting_id: string | null };
  days_in_stage: number;
  sla_breached: boolean;
  tags: string[];
  votes: { mine: string | null; hidden: boolean; count: number };
  applied_at: string;
  stage_entered_at: string;
  intake_status: string;
  headline: string | null;
  city: string | null;
  rejection_send_at: string | null;
  spam_suspected: boolean;
  job_id: string;
  job_title: string | null;
  owner_id: string | null;
}
export type Role =
  "owner" | "admin" | "recruiter" | "hiring_manager" | "interviewer" | "viewer" | "employee";

export interface Me {
  user: { id: string; name: string; actor_type: string };
  org: {
    id: string;
    name: string;
    slug: string;
    plan: string;
    logo_url: string | null;
    verified: boolean;
  };
  role: Role;
  capabilities: Record<string, "all" | "team" | "assigned" | "none">;
  settings: Record<string, unknown>;
  org_settings: Record<string, unknown>;
  careers_slug: string | null;
  plan: {
    plan: string;
    limits: Record<string, number | null>;
    usage: Record<string, number>;
    reserved?: Record<string, number>;
    zip_intake_limit?: number;
    zip_max_bytes?: number;
  } | null;
}

export interface Tasks {
  reviews_waiting: number;
  scorecards_pending: {
    interview_id: string;
    job_title: string;
    ended_at: string;
    overdue: boolean;
  }[];
  upcoming_interviews: { id: string; kind: string; starts_at: string; job_title: string }[];
  approvals_waiting: number;
  drafts_waiting: number;
  stale_applications: number;
  human_review_requests: { id: string; application_id: string; due_at: string }[];
  my_job_ids: string[];
}

export interface Page<T> {
  items: T[];
  next_cursor?: string | null;
  has_more?: boolean;
  total?: number;
}

export interface Member {
  user_id: string;
  name: string;
  email: string | null;
  role: Role;
  avatar_color?: string | null;
  active?: boolean;
}

export interface BoardFeed {
  format: "linkedin" | "jobs-xml";
  url: string;
  json_url: string;
  reads: number;
  last_read_at: string | null;
  last_agent: string | null;
}

export interface FeedOverview {
  available: boolean;
  reason: string | null;
  site_url?: string;
  rss?: Pick<BoardFeed, "url" | "reads" | "last_read_at" | "last_agent"> & { jobs: number };
  boards?: (BoardFeed & {
    board: string;
    label: string;
    jobs: number;
    needs: string[];
    skipped: { job_id: string; title: string; problems: string[] }[];
  })[];
  settings: { linkedin_company_id: string | null; poster_email: string | null };
}

export interface CompanionStatus {
  devices: number;
  online: number;
  open_tasks: number;
  last_seen_at: string | null;
}

export interface CompanionTask {
  id: string;
  publication_id: string;
  kind: "publish_job" | "remove_job" | "sync_applicants" | string;
  provider: string;
  status:
    | "queued"
    | "claimed"
    | "running"
    | "attention"
    | "done"
    | "failed"
    | "cancelled"
    | "expired"
    | string;
  progress: string | null;
  attention: { code: string; message: string } | null;
  error: string | null;
  created_at: string | null;
}

export interface JobCompanion {
  available: boolean;
  status: CompanionStatus | null;
  tasks: CompanionTask[];
}

export interface Channel {
  channel: string;
  label: string;
  mode: "resana" | "careers" | "api" | "own_channel" | "guided_manual" | "feed" | "companion";
  available: boolean;
  reason: string | null;
  connection_id: string | null;
  kind: string;
  provider?: string;
  guided_available?: boolean;
  feed?: BoardFeed | null;
  companion?: CompanionStatus | null;
  companion_served?: boolean;
}

export interface Publication {
  id: string;
  job_id: string;
  channel: string;
  label: string;
  mode: Channel["mode"];
  status: string;
  connection_id: string | null;
  scheduled_at: string | null;
  variant_text: string | null;
  url: string | null;
  external_ref: string | null;
  tracking_code: string;
  tracking_url: string;
  stats: { views: number; clicks: number; applies: number; unknown: boolean };
  cost: { amount: number; currency: string } | null;
  failure_count: number;
  last_error: string | null;
  manual_kit: { text?: string; checklist?: string[]; tracking_url?: string } | null;
  links?: { manage_url?: string; applicants_url?: string };
  synced_at?: string | null;
  posted_at: string | null;
  created_at: string;
  version: number;
}

export interface Evidence {
  quote: string;
  page?: number | null;
}

export interface ScreeningCriterion {
  criterion_id: string;
  text: string;
  kind: "must" | "nice";
  weight: number;
  verdict: "met" | "partial" | "not_met" | "unknown";
  evidence: Evidence[];
  reasoning?: string | null;
}

export interface Screening {
  application_id: string;
  band: Band | null;
  status: string;
  criteria: ScreeningCriterion[];
  knockouts: { question: string; answer: unknown; expected: unknown; mismatch?: boolean }[];
  match_score: number | null;
  model_version: string | null;
  prompt_version: string | null;
  review_status: string | null;
  criteria_version: number | null;
  created_at?: string;
}

export interface Note {
  id: string;
  author: { type: string; id: string; name: string };
  body: string;
  mentions: string[];
  visibility: "team" | "private";
  edited: boolean;
  created_at: string;
}

export interface Votes {
  mine: string | null;
  hidden: boolean;
  votes: { user_id: string; name: string; vote: string; at: string }[];
  tally: Record<string, number> | null;
  count: number;
}

export interface ActivityItem {
  id: string;
  kind: string;
  at: string;
  actor: { type: string; id: string; name?: string | null } | null;
  meta: Record<string, unknown>;
  summary?: string | null;
}

export interface Interview {
  id: string;
  application_id: string;
  job_id: string;
  job_title?: string;
  candidate_name?: string;
  kind: string;
  status: string;
  starts_at: string | null;
  ends_at: string | null;
  duration_min: number;
  interviewers: { user_id: string; name: string; submitted?: boolean }[];
  meeting_url: string | null;
  location: string | null;
  kit?: { questions?: string[]; attributes?: { name: string; guide?: string }[] } | null;
  my_scorecard_submitted?: boolean;
}

export interface Scorecard {
  id: string;
  interviewer_id: string;
  interviewer_name?: string;
  attributes: { name: string; rating: number; evidence: string }[];
  recommendation: string;
  notes: string | null;
  submitted_at: string;
}

export interface Offer {
  id: string;
  application_id: string;
  job_id: string;
  job_title?: string;
  candidate_name?: string;
  status: string;
  salary: { amount: number; currency: string } | null;
  benefits: string | null;
  start_date: string;
  employment_type: string;
  probation_months: number;
  expires_at: string | null;
  sent_at: string | null;
  responded_at: string | null;
  version: number;
  approval?: {
    status: string;
    approver_ids: string[];
    decisions: { by: string; decision: string; comment?: string }[];
  } | null;
  can_view_amount?: boolean;
}

export interface Approval {
  id: string;
  type: "job" | "offer";
  subject_id: string;
  title: string;
  requested_by: string;
  created_at: string;
  channels?: unknown[];
  reason?: string | null;
}

export interface Draft {
  id: string;
  kind: string;
  status: string;
  subject_id: string;
  job_id: string | null;
  job_title: string | null;
  display_name: string | null;
  payload: Record<string, unknown>;
  requested_by: { type: string; id: string };
  created_at: string;
  expires_at: string | null;
  message_preview: string | null;
}

export interface Notification {
  id: string;
  kind: string;
  title: string;
  body: string | null;
  link: string | null;
  created_at: string;
  read: boolean;
}

export interface CandidateListItem {
  id: string;
  name: string;
  name_latin: string | null;
  headline: string | null;
  city: string | null;
  tags: string[];
  applications: number;
  updated_at: string;
}

export interface CandidateApplication {
  id: string;
  job_id: string;
  job_title: string;
  job_title_en: string | null;
  stage: string;
  stage_en: string | null;
  stage_category: string;
  status: string;
  band: Band | null;
  applied_at: string;
}

export interface FieldSource {
  source: string;
  confidence?: number;
  low_confidence?: boolean;
}

export interface CandidateDetail {
  id: string;
  name: string;
  name_latin: string | null;
  headline: string | null;
  city: string | null;
  links: string[];
  emails: string[];
  phones: string[];
  tags: string[];
  profile: {
    skills?: string[] | null;
    years_experience?: number | null;
    education?: string | null;
    languages?: string[] | null;
    headline?: string | null;
    [key: string]: unknown;
  };
  field_sources: Record<string, FieldSource>;
  talent_pool_opt_in: boolean;
  resana_user_id: string | null;
  created_at: string;
  updated_at: string;
  applications: CandidateApplication[];
  files: { id: string; name: string; parse_status: string; created_at: string }[];
  version: number;
}

export interface KitAttribute {
  name: string;
  guidance?: string | null;
}

export interface InterviewKit {
  questions?: string[];
  attributes?: KitAttribute[];
}

export interface InterviewItem {
  id: string;
  application_id: string;
  job_id: string;
  job_title: string;
  job_title_en: string | null;
  candidate_name: string;
  kind: string;
  status: string;
  starts_at: string | null;
  ends_at: string | null;
  duration_min: number;
  interviewers: { user_id: string; name: string }[];
  location: { id: string; name: string; address: string | null; map_url: string | null } | null;
  meeting_url: string | null;
  reschedule_count: number;
  kit: InterviewKit | null;
  my_scorecard_id: string | null;
  is_interviewer: boolean;
  can_cancel?: boolean;
  can_mark_no_show?: boolean;
  version: number;
}

export interface ScorecardItem {
  id: string;
  interviewer_id: string;
  interviewer: string;
  attributes: { name: string; rating: number; evidence?: string }[];
  recommendation: string;
  notes: string | null;
  submitted_at: string;
  editable_until: string;
}

export interface ScorecardList {
  hidden: boolean;
  submitted: number;
  expected: number;
  items: ScorecardItem[];
}

export interface Debrief {
  application_id: string;
  interviews: {
    id: string;
    kind: string;
    starts_at: string | null;
    status: string;
    interviewers: string[];
  }[];
  matrix: {
    attribute: string;
    ratings: { scorecard_id: string; interviewer: string; rating: number | null }[];
  }[];
  recommendations: Record<string, number>;
  votes: { user_id: string; name: string; vote: string }[];
  notes: { id: string; author_id: string; body: string; at: string }[];
  summary: {
    available: boolean;
    sentences: { text: string; refs: string[] }[];
    prompt_version?: string;
  };
  scorecards: { id: string; interviewer: string; recommendation: string }[];
}

export interface ApprovalPerson {
  user_id: string;
  name: string | null;
  active: boolean;
  decided: boolean;
}

export interface ApprovalDecision {
  by: string;
  decision: string;
  comment?: string | null;
  at?: string;
}

export interface ApprovalStep {
  name: string | null;
  when: string;
  rule: "any" | "all";
  status: string;
  people: ApprovalPerson[];
  left_out: ApprovalPerson[];
  covered: boolean;
  decisions: ApprovalDecision[];
}

export interface StuckApproval {
  id: string;
  type: "job" | "offer";
  subject_id: string;
  title: string;
  title_en: string | null;
  step: string | null;
  people: ApprovalPerson[];
  created_at: string;
}

export interface OfferItem {
  id: string;
  application_id: string;
  job_id: string;
  job_title: string;
  job_title_en: string | null;
  candidate_name: string;
  status: string;
  salary: { amount: number; currency: string } | null;
  amount_hidden: boolean;
  benefits: string | null;
  start_date: string | null;
  employment_type: string;
  probation_months: number | null;
  expires_at: string | null;
  version: number;
  approved_version: number | null;
  document_url: string | null;
  sent_at: string | null;
  responded_at: string | null;
  decline_reason_code: string | null;
  acceptance: Record<string, unknown> | null;
  approval: {
    id: string;
    status: string;
    approver_ids: string[];
    decisions: ApprovalDecision[];
    can_decide: boolean;
    steps: ApprovalStep[];
    people: ApprovalPerson[];
    rule: "any" | "all";
    stuck: boolean;
    can_reassign: boolean;
  } | null;
  preview_html: string | null;
  created_at: string;
}

export interface ApprovalRequest {
  id: string;
  type: "job" | "offer";
  subject_id: string;
  title: string;
  title_en: string | null;
  requested_by: string;
  created_at: string;
  channels?: { channel: string }[] | string[];
  reason?: string | null;
  pay?: LocalizedText | null;
}

export interface ActionDraft {
  id: string;
  kind: string;
  status: string;
  subject_id: string;
  job_id: string | null;
  job_title: string | null;
  job_title_en: string | null;
  display_name: string | null;
  payload: Record<string, unknown>;
  requested_by: { type: string; id: string };
  created_at: string;
  expires_at: string;
  message_preview: string | null;
  pay?: LocalizedText | null;
  irreversible: boolean;
}

export interface LocalizedText {
  en: string;
  fa: string;
}

export interface CareersDraft {
  headline?: LocalizedText | string;
  intro?: LocalizedText | string;
  benefits?: (LocalizedText | string)[];
  team?: { name: string; role?: LocalizedText | string | null; photo_url?: string | null }[];
  faq?: { q: LocalizedText | string; a: LocalizedText | string }[];
  theme?: { accent?: string | null; logo_url?: string | null };
  sections?: string[];
}

export interface CareersSiteView {
  id: string;
  slug: string;
  draft: CareersDraft;
  published: CareersDraft | null;
  published_version: number;
  custom_domain: string | null;
  domain: {
    domain?: string;
    status?: string;
    records?: { type: string; name: string; value: string }[];
    tls?: string;
  };
  versions: { version: number; at: string; by: string; rollback_of?: number }[];
  version: number;
  suspended: boolean;
}
