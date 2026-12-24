"use client";

import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Input, Select, Switch } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { useTranslations } from "next-intl";
import { type ReactNode, useState } from "react";
import { api } from "@/lib/api/browser";
import { SaveBar } from "./save-bar";
import { useSave } from "./use-save";

type Settings = Record<string, unknown>;

const TOGGLES = {
  screening: ["auto_screen", "anonymous_review", "hide_university", "self_id_form", "earlier_applicants"],
  communication: ["auto_ack"],
  interviews: ["auto_video_links"],
  approvals: ["job_approval", "offer_approval", "show_salary", "hm_can_reject", "pay_statistics"],
} as const;

const TOGGLE_LABEL: Record<string, string> = {
  auto_screen: "autoScreen",
  anonymous_review: "anonymous",
  hide_university: "hideUniversity",
  self_id_form: "selfId",
  auto_ack: "autoAck",
  job_approval: "jobApproval",
  offer_approval: "offerApproval",
  show_salary: "showSalary",
  hm_can_reject: "hmCanReject",
  earlier_applicants: "earlierApplicants",
  auto_video_links: "autoVideoLinks",
  pay_statistics: "payStatistics",
};

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-4 py-3">
      <span className="text-sm">{label}</span>
      {children}
    </div>
  );
}

export function GeneralSettings({ initial, canEdit }: { initial: Settings; canEdit: boolean }) {
  const t = useTranslations("settings");
  const [data, setData] = useState(initial);
  const [changed, setChanged] = useState<Settings>({});
  const { busy, run } = useSave();

  function set(key: string, value: unknown) {
    setData((d) => ({ ...d, [key]: value }));
    setChanged((c) => ({ ...c, [key]: value }));
  }

  async function save() {
    const next = await run(() => api<Settings>("/v1/settings", { method: "PATCH", body: changed }));
    if (next) {
      setData(next);
      setChanged({});
    }
  }

  const toggle = (key: string) => (
    <Row key={key} label={t(`general.${TOGGLE_LABEL[key]}`)}>
      <Switch checked={Boolean(data[key])} disabled={!canEdit} onChange={(value) => set(key, value)} label={t(`general.${TOGGLE_LABEL[key]}`)} />
    </Row>
  );
  const number = (key: string, label: string, min: number, max: number) => (
    <Row label={label}>
      <Input type="number" min={min} max={max} className="w-24" disabled={!canEdit} value={String(data[key] ?? "")} onChange={(e) => set(key, Number(e.target.value))} aria-label={label} />
    </Row>
  );

  return (
    <Card>
      <CardHeader title={t("sections.general")} description={canEdit ? undefined : t("adminOnly")} />
      <CardBody className="flex flex-col gap-6">
        <Row label={t("general.language")}>
          <Select value={String(data.default_locale ?? "en")} disabled={!canEdit} onChange={(e) => set("default_locale", e.target.value)} className="w-40" aria-label={t("general.language")}>
            <option value="en">English</option>
            <option value="fa">فارسی</option>
          </Select>
        </Row>
        <section>
          <SectionTitle as="h3" className="mb-1 text-sm font-bold">{t("general.screening")}</SectionTitle>
          <div className="divide-y divide-line">{TOGGLES.screening.map(toggle)}</div>
        </section>
        <section>
          <SectionTitle as="h3" className="mb-1 text-sm font-bold">{t("general.communication")}</SectionTitle>
          <div className="divide-y divide-line">
            {TOGGLES.communication.map(toggle)}
            <Row label={t("general.rejectionTiming")}>
              <Select value={String(data.rejection_timing ?? "next_business_morning")} disabled={!canEdit} onChange={(e) => set("rejection_timing", e.target.value)} className="w-56" aria-label={t("general.rejectionTiming")}>
                {["immediate", "next_business_morning"].map((v) => (
                  <option key={v} value={v}>
                    {t(`general.rejectionTimings.${v}`)}
                  </option>
                ))}
              </Select>
            </Row>
            {number("still_reviewing_days", t("general.stillReviewing"), 3, 60)}
            {number("candidate_silent_days", t("general.silentDays"), 0, 60)}
            {number("scheduling_link_hours", t("general.schedulingHours"), 12, 336)}
          </div>
        </section>
        <section>
          <SectionTitle as="h3" className="mb-1 text-sm font-bold">{t("general.interviews")}</SectionTitle>
          <div className="divide-y divide-line">
            {TOGGLES.interviews.map(toggle)}
            <Row label={t("general.videoBase")}>
              <Input
                dir="ltr"
                type="url"
                className="w-64 max-w-full"
                disabled={!canEdit}
                value={String(data.video_meeting_base ?? "")}
                placeholder="https://meet.jit.si"
                onChange={(e) => set("video_meeting_base", e.target.value.trim() || null)}
                aria-label={t("general.videoBase")}
              />
            </Row>
            {number("interviewer_weekly_limit", t("general.weeklyLimit"), 0, 60)}
          </div>
        </section>
        <section>
          <SectionTitle as="h3" className="mb-1 text-sm font-bold">{t("general.approvals")}</SectionTitle>
          <div className="divide-y divide-line">
            {TOGGLES.approvals.map(toggle)}
            {number("offer_deadline_days", t("general.offerDeadline"), 1, 30)}
            {number("scorecard_deadline_hours", t("general.scorecardDeadline"), 2, 168)}
          </div>
        </section>
        {canEdit ? <SaveBar busy={busy} disabled={Object.keys(changed).length === 0} onSave={save} /> : null}
      </CardBody>
    </Card>
  );
}
