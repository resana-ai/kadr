import { Skeleton } from "@resana/ui/feedback";
import { Suspense } from "react";
import { RulesView } from "@/components/automation/rules-view";
import type { AutomationRule, RuleOptions } from "@/components/automation/types";
import { FieldsManager } from "@/components/fields/fields-manager";
import { ProposedValues } from "@/components/fields/proposed-values";
import type { CustomField, ProposedValue } from "@/components/fields/types";
import { apiGet, apiTry } from "@/lib/api/server";
import type { Job } from "@/lib/types";

async function Automation({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const job = await apiGet<Job>(`/v1/jobs/${id}`);
  const canEdit = Boolean(job.capabilities.manage) && job.status !== "archived";
  const [rules, options, fields, proposed] = await Promise.all([
    apiGet<{ items: AutomationRule[] }>(`/v1/automation-rules?job_id=${id}`),
    canEdit ? apiGet<RuleOptions>(`/v1/automation-rules/options?job_id=${id}`) : null,
    apiGet<{ items: CustomField[] }>(`/v1/custom-fields?job_id=${id}&inactive=${canEdit}`),
    apiTry<{ items: ProposedValue[] }>(`/v1/custom-fields/proposed?job_id=${id}`),
  ]);
  return (
    <div className="flex flex-col gap-6">
      <RulesView rules={rules.items} options={options} jobId={id} canEdit={canEdit} />
      <FieldsManager fields={fields.items} jobId={id} canEdit={canEdit} />
      {proposed?.items.length ? <ProposedValues initial={proposed.items} /> : null}
    </div>
  );
}

export default function AutomationPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense
      fallback={
        <div className="flex flex-col gap-6">
          <Skeleton className="h-64 rounded-card" />
          <Skeleton className="h-48 rounded-card" />
        </div>
      }
    >
      <Automation params={params} />
    </Suspense>
  );
}
