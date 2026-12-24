import { Badge } from "@resana/ui/badge";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { formatDateTime } from "@resana/ui/jalali";
import { ShieldCheck, TriangleAlert } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { ReassignButton } from "@/components/approvals/reassign-button";
import type { ApprovalPerson, ApprovalStep, OfferItem } from "@/lib/types";

const TONE = { approved: "success", pending: "sky", waiting: "neutral", changes_requested: "danger", cancelled: "neutral" } as const;

export function ApprovalSteps({ approval }: { approval: NonNullable<OfferItem["approval"]> }) {
  const t = useTranslations("offers.steps");
  const approvals = useTranslations("approvals.reassign");
  const locale = useLocale() as "fa" | "en";
  const names = (people: ApprovalPerson[]) => people.map((p) => p.name ?? approvals("unknown")).join(locale === "fa" ? "، " : ", ");
  const steps: ApprovalStep[] = approval.steps.length
    ? approval.steps
    : [{ name: null, when: "always", rule: approval.rule, status: approval.status, people: approval.people, left_out: [], covered: false, decisions: approval.decisions }];
  const who = new Map(steps.flatMap((s) => s.people).map((p) => [p.user_id, p.name]));

  return (
    <Card>
      <CardHeader title={t("title")} description={steps.length > 1 ? t("order", { count: steps.length }) : undefined} icon={<ShieldCheck className="size-4" strokeWidth={1.75} />} />
      <ol className="divide-y divide-line text-sm">
        {steps.map((step, i) => (
          <li key={i} className="flex flex-col gap-1.5 px-5 py-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="font-semibold">{step.name ?? t("single")}</p>
              <Badge tone={TONE[step.status as keyof typeof TONE] ?? "neutral"}>{t(`status.${step.status in TONE ? step.status : "waiting"}`)}</Badge>
            </div>
            <p className="text-muted">
              {step.people.length > 1 ? `${t(step.rule === "all" ? "all" : "any")} ` : ""}
              {names(step.people)}
            </p>
            {step.left_out.length ? (
              <p className="flex gap-2 text-xs leading-5 text-muted">
                <TriangleAlert className="mt-0.5 size-3.5 shrink-0" strokeWidth={1.75} aria-hidden />
                {t(step.covered ? "covered" : "leftOut", { names: names(step.left_out) })}
              </p>
            ) : null}
            {step.decisions.map((d, n) => (
              <div key={n} className="text-xs leading-5 text-muted">
                <p>
                  {t(d.decision === "approved" ? "approvedBy" : "changesBy", { name: who.get(d.by) ?? approvals("unknown") })}
                  {d.at ? ` · ${formatDateTime(d.at, locale)}` : ""}
                </p>
                {d.comment ? <p className="text-fg">{d.comment}</p> : null}
              </div>
            ))}
          </li>
        ))}
      </ol>
      {approval.stuck ? (
        <CardBody className="flex flex-col items-start gap-3 border-t border-line text-sm">
          <p>{t(approval.can_reassign ? "stuckAdmin" : "stuck")}</p>
          {approval.can_reassign ? <ReassignButton approvalId={approval.id} people={approval.people} /> : null}
        </CardBody>
      ) : null}
    </Card>
  );
}
