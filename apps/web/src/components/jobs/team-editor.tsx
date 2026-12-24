"use client";

import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Avatar } from "@resana/ui/feedback";
import { Select } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { Plus, Trash2, Users } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { Member } from "@/lib/types";

const ROLES = ["owner_recruiter", "recruiter", "hiring_manager", "interviewer", "coordinator", "approver", "viewer"] as const;

export function TeamEditor({
  jobId,
  initial,
  members,
  canEdit,
}: {
  jobId: string;
  initial: { user_id: string; role_in_job: string }[];
  members: Member[];
  canEdit: boolean;
}) {
  const t = useTranslations("team");
  const roles = useTranslations("job.overview.teamRoles");
  const orgRoles = useTranslations("shell.roles");
  const common = useTranslations("common");
  const toast = useToast();
  const router = useRouter();
  const [rows, setRows] = useState(initial);
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);
  const byId = new Map(members.map((m) => [m.user_id, m]));
  const available = members.filter((m) => !rows.some((r) => r.user_id === m.user_id) && m.role !== "employee");

  async function save() {
    setBusy(true);
    try {
      await api(`/v1/jobs/${jobId}/team`, { method: "PUT", body: { members: rows } });
      toast.push({ tone: "success", title: t("saved") });
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="max-w-3xl">
      <CardHeader
        title={t("title")}
        description={t("description")}
        icon={<Users className="size-5" strokeWidth={1.75} aria-hidden />}
        action={
          canEdit ? (
            <Button variant="primary" size="sm" onClick={save} loading={busy}>
              {common("save")}
            </Button>
          ) : null
        }
      />
      <ul className="divide-y divide-line">
        {rows.map((row) => {
          const member = byId.get(row.user_id);
          return (
            <li key={row.user_id} className="flex flex-col gap-3 px-5 py-3 sm:flex-row sm:items-center">
              <span className="flex min-w-0 flex-1 items-center gap-3">
                <Avatar name={member?.name ?? row.user_id} color={member?.avatar_color} size={36} />
                <span className="min-w-0">
                  <span className="block truncate font-semibold">{member?.name ?? row.user_id}</span>
                  <span className="block text-xs text-muted">{member ? orgRoles(member.role) : ""}</span>
                </span>
              </span>
              <label className="sr-only" htmlFor={`role-${row.user_id}`}>
                {t("role")}
              </label>
              <Select
                id={`role-${row.user_id}`}
                value={row.role_in_job}
                disabled={!canEdit}
                onChange={(e) => setRows((all) => all.map((r) => (r.user_id === row.user_id ? { ...r, role_in_job: e.target.value } : r)))}
                className="sm:w-48"
              >
                {ROLES.map((r) => (
                  <option key={r} value={r}>
                    {roles(r)}
                  </option>
                ))}
              </Select>
              {canEdit ? (
                <button
                  type="button"
                  onClick={() => setRows((all) => all.filter((r) => r.user_id !== row.user_id))}
                  className="grid size-9 place-items-center rounded-full text-muted hover:bg-red-copper/10 hover:text-red-copper"
                  aria-label={t("remove", { name: member?.name ?? row.user_id })}
                >
                  <Trash2 className="size-4" strokeWidth={1.75} aria-hidden />
                </button>
              ) : null}
            </li>
          );
        })}
      </ul>
      {canEdit && available.length ? (
        <CardBody className="flex flex-col gap-2 border-t border-line sm:flex-row">
          <label className="sr-only" htmlFor="add-member">
            {t("add")}
          </label>
          <Select id="add-member" value={adding} onChange={(e) => setAdding(e.target.value)} className="flex-1">
            <option value="">{t("choose")}</option>
            {available.map((m) => (
              <option key={m.user_id} value={m.user_id}>
                {m.name} — {orgRoles(m.role)}
              </option>
            ))}
          </Select>
          <Button
            variant="outline"
            disabled={!adding}
            onClick={() => {
              const member = byId.get(adding);
              const role = member?.role === "hiring_manager" ? "hiring_manager" : member?.role === "interviewer" ? "interviewer" : member?.role === "viewer" ? "viewer" : "recruiter";
              setRows((all) => [...all, { user_id: adding, role_in_job: role }]);
              setAdding("");
            }}
            icon={<Plus className="size-4" aria-hidden />}
          >
            {t("add")}
          </Button>
        </CardBody>
      ) : null}
    </Card>
  );
}
