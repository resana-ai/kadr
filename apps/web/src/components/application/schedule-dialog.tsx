"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Skeleton } from "@resana/ui/feedback";
import { Field } from "@resana/ui/field";
import { Checkbox, Input, Select } from "@resana/ui/input";
import { formatDateTime } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery } from "@tanstack/react-query";
import { CalendarCheck2, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

interface Interviewer {
  user_id: string;
  name: string;
  on_team: boolean;
  interviews: number;
  waiting: number;
  owed_scorecards: number;
  free_slots: number;
  blocked: "referred" | "at_limit" | "no_free_time" | null;
}

const KINDS = ["phone_screen", "technical", "onsite", "panel", "final", "other"] as const;

export function ScheduleDialog({
  applicationId,
  displayName,
  team,
  open,
  onClose,
  onDone,
}: {
  applicationId: string;
  displayName: string;
  team: { user_id: string; name: string; role_in_job: string }[];
  open: boolean;
  onClose: () => void;
  onDone: () => void;
}) {
  const t = useTranslations("schedule");
  const kinds = useTranslations("dashboard.kinds");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const defaults = team.filter((m) => m.role_in_job === "interviewer").map((m) => m.user_id);
  const [kind, setKind] = useState<(typeof KINDS)[number]>("technical");
  const [picked, setPicked] = useState<string[] | null>(defaults.length ? defaults : null);
  const [duration, setDuration] = useState(60);
  const [meeting, setMeeting] = useState("");
  const [busy, setBusy] = useState(false);
  const [full, setFull] = useState<string | null>(null);
  const [slots, setSlots] = useState<{ start: string; end: string }[] | null>(null);
  const panel = useQuery({
    queryKey: ["interviewers", applicationId, duration],
    queryFn: () => api<{ items: Interviewer[]; suggested: string[]; weekly_limit: number | null }>(`/v1/applications/${applicationId}/interviewers?duration_min=${duration}`),
    enabled: open,
  });
  const people = picked ?? panel.data?.suggested ?? [];

  async function submit(overLimit = false) {
    setBusy(true);
    try {
      const start = new Date(Date.now() + 24 * 3600 * 1000);
      const res = await api<{ slots: { start: string; end: string }[] }>("/v1/interviews", {
        body: {
          application_id: applicationId,
          kind,
          interviewer_ids: people,
          duration_min: duration,
          window_from: start.toISOString(),
          window_to: new Date(start.getTime() + 10 * 24 * 3600 * 1000).toISOString(),
          slots_count: 3,
          meeting_url: meeting || null,
          over_limit: overLimit,
        },
      });
      setSlots(res.slots);
      onDone();
    } catch (error) {
      const e = error instanceof ApiError ? error : null;
      if (e?.code === "KADR_INTERVIEWER_LIMIT") {
        setFull(e.problem.detail ?? "");
        return;
      }
      toast.push({ tone: "error", title: e?.code === "KADR_NO_AVAILABLE_SLOTS" ? t("noSlots") : common("errorTitle"), description: e?.message });
    } finally {
      setBusy(false);
    }
  }

  function close() {
    setSlots(null);
    setFull(null);
    onClose();
  }

  return (
    <Dialog
      open={open}
      onClose={close}
      title={t("title", { name: displayName })}
      description={t("description")}
      size="md"
      footer={
        slots ? (
          <Button variant="solid" onClick={close}><X aria-hidden />
            {common("close")}
          </Button>
        ) : (
          <>
            <Button variant="ghost" onClick={close}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button variant="primary" onClick={() => void submit(full !== null)} loading={busy} disabled={!people.length}>
              {t(full === null ? "submit" : "submitOver")}
            </Button>
          </>
        )
      }
    >
      {slots ? (
        <div className="flex flex-col items-center gap-4 py-4 text-center">
          <span className="grid size-14 place-items-center rounded-full bg-success/12 text-success">
            <CalendarCheck2 className="size-7" strokeWidth={1.75} aria-hidden />
          </span>
          <p className="font-bold">{t("sent")}</p>
          <ul className="flex w-full flex-col gap-2">
            {slots.map((s) => (
              <li key={s.start} className="rounded-xl bg-surface-2 px-4 py-2 text-sm">
                {formatDateTime(s.start, locale)}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("kind")}>
              {(p) => (
                <Select {...p} value={kind} onChange={(e) => setKind(e.target.value as (typeof KINDS)[number])}>
                  {KINDS.map((k) => (
                    <option key={k} value={k}>
                      {kinds(k)}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("duration")}>
              {(p) => (
                <Select {...p} value={duration} onChange={(e) => setDuration(Number(e.target.value))}>
                  {[30, 45, 60, 90].map((d) => (
                    <option key={d} value={d}>
                      {t("minutes", { count: d })}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </div>
          <fieldset>
            <legend className="mb-2 text-sm font-medium">{t("interviewers")}</legend>
            {panel.isPending ? <Skeleton className="h-24 rounded-xl" /> : null}
            {panel.isError ? <p className="text-sm text-muted">{t("peopleFailed")}</p> : null}
            <ul className="flex max-h-72 flex-col gap-3 overflow-y-auto">
              {(panel.data?.items ?? []).map((m) => (
                <li key={m.user_id}>
                  <Checkbox
                    label={m.name}
                    checked={people.includes(m.user_id)}
                    disabled={m.blocked === "referred"}
                    onChange={(e) => {
                      setPicked(e.target.checked ? [...people, m.user_id] : people.filter((x) => x !== m.user_id));
                      setFull(null);
                    }}
                  />
                  <p className="ms-7 mt-0.5 text-xs leading-5 text-muted">
                    {[
                      m.on_team ? t("onTeam") : null,
                      t("load", { count: m.interviews + m.waiting }),
                      m.owed_scorecards ? t("owed", { count: m.owed_scorecards }) : null,
                      m.blocked ? t(`blocked.${m.blocked}`) : null,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                </li>
              ))}
            </ul>
            {full !== null ? (
              <p role="alert" className="mt-3 rounded-xl border border-line bg-surface-2 p-3 text-sm">
                {t("full", { names: full })}
              </p>
            ) : null}
          </fieldset>
          <Field label={t("meeting")} hint={t("meetingHint")}>
            {(p) => <Input {...p} dir="ltr" value={meeting} onChange={(e) => setMeeting(e.target.value)} placeholder="https://" />}
          </Field>
        </div>
      )}
    </Dialog>
  );
}
