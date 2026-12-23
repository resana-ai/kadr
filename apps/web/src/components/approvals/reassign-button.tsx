"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Select } from "@resana/ui/input";
import { useQuery } from "@tanstack/react-query";
import { UserRoundCog } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useSave } from "@/components/settings/use-save";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import type { ApprovalPerson, Member } from "@/lib/types";

export function ReassignButton({ approvalId, people }: { approvalId: string; people: ApprovalPerson[] }) {
  const t = useTranslations("approvals.reassign");
  const router = useRouter();
  const { busy, run } = useSave();
  const gone = people.filter((p) => !p.active && !p.decided);
  const [open, setOpen] = useState(false);
  const [from, setFrom] = useState(gone[0]?.user_id ?? "");
  const [to, setTo] = useState("");
  const [reason, setReason] = useState("");
  const members = useQuery({ queryKey: ["members"], queryFn: () => api<{ items: Member[] }>("/v1/members"), enabled: open });
  const choices = (members.data?.items ?? []).filter((m) => m.role !== "employee" && !people.some((p) => p.user_id === m.user_id));
  if (!gone.length) return null;

  async function save() {
    const done = await run(() => api(`/v1/approvals/${approvalId}/reassign`, { method: "POST", body: { from_user_id: from, to_user_id: to, reason: reason.trim() || null } }), t("done"));
    if (!done) return;
    setOpen(false);
    router.refresh();
  }

  return (
    <>
      <Button size="sm" variant="outline" onClick={() => setOpen(true)} icon={<UserRoundCog className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("open")}
      </Button>
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title={t("title")}
        description={t("description")}
        size="sm"
        footer={
          <Button variant="primary" onClick={() => void save()} loading={busy} disabled={!from || !to}>
            {t("save")}
          </Button>
        }
      >
        <div className="flex flex-col gap-4">
          <Field label={t("from")}>
            {(p) => (
              <Select {...p} value={from} onChange={(e) => setFrom(e.target.value)}>
                {gone.map((g) => (
                  <option key={g.user_id} value={g.user_id}>
                    {g.name ?? t("unknown")}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label={t("to")} error={members.isError ? t("membersFailed") : undefined}>
            {(p) => (
              <Select {...p} value={to} onChange={(e) => setTo(e.target.value)}>
                <option value="">{members.isPending ? t("loading") : t("choose")}</option>
                {choices.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label={t("reason")}>{(p) => <Input {...p} value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />}</Field>
        </div>
      </Dialog>
    </>
  );
}
