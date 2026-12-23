import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { RulesView } from "@/components/automation/rules-view";
import type { AutomationRule, RuleOptions } from "@/components/automation/types";
import { FieldsManager } from "@/components/fields/fields-manager";
import { ProposedValues } from "@/components/fields/proposed-values";
import type { CustomField, ProposedValue } from "@/components/fields/types";
import { CompanionSettings } from "@/components/settings/companion";
import { FeedsSettings } from "@/components/settings/feeds";
import { GeneralSettings } from "@/components/settings/general";
import { type Holiday, HolidaysSettings } from "@/components/settings/holidays";
import { type JobTemplate, JobTemplatesSettings } from "@/components/settings/job-templates";
import {
  type ApproverCheck,
  OfferSteps,
  type OfferStepSetting,
} from "@/components/settings/offer-steps";
import { type OfferTemplate, OfferTemplatesSettings } from "@/components/settings/offer-templates";
import { MembersSettings } from "@/components/settings/members";
import { type PipelineTemplate, PipelinesSettings } from "@/components/settings/pipelines";
import { PlanSettings } from "@/components/settings/plan";
import { PreferencesSettings } from "@/components/settings/preferences";
import { PrivacySettings } from "@/components/settings/privacy";
import { type Reason, ReasonsSettings } from "@/components/settings/reasons";
import { isSection } from "@/components/settings/sections";
import { StructureSettings } from "@/components/settings/structure";
import { TemplateTabs } from "@/components/settings/template-tabs";
import { type Template, TemplatesSettings } from "@/components/settings/templates";
import { WebhooksSettings } from "@/components/settings/webhooks";
import { apiGet, apiTry } from "@/lib/api/server";
import { env } from "@/lib/env";
import type { FeedOverview, Me, Member } from "@/lib/types";

type Params = Promise<{ locale: string; section: string }>;
type Search = Promise<{ year?: string; kind?: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale, section } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: isSection(section) ? t(`sections.${section}`) : t("title") };
}

export default async function SettingsSection({
  params,
  searchParams,
}: {
  params: Params;
  searchParams: Search;
}) {
  const [{ section }, { year, kind }] = await Promise.all([params, searchParams]);
  const me = await apiGet<Me>("/v1/me");
  const admin = me.role === "owner" || me.role === "admin";
  switch (section) {
    case "general": {
      const [initial, check, members] = await Promise.all([
        apiGet<Record<string, unknown>>("/v1/settings"),
        admin ? apiGet<ApproverCheck>("/v1/settings/approvers") : null,
        admin ? apiGet<{ items: Member[] }>("/v1/members") : null,
      ]);
      return (
        <div className="flex flex-col gap-6">
          <GeneralSettings initial={initial} canEdit={admin} />
          {check && members ? (
            <OfferSteps
              initial={(initial.offer_approval_steps as OfferStepSetting[] | null) ?? []}
              defaults={(initial.offer_approver_ids as string[] | null) ?? []}
              members={members.items}
              check={check}
            />
          ) : null}
        </div>
      );
    }
    case "preferences":
      return (
        <PreferencesSettings
          initial={await apiGet("/v1/me/settings")}
          noticesUrl={`${env.issuerUrl}/account/notifications`}
        />
      );
    case "members":
      return (
        <MembersSettings
          members={
            (
              await apiGet<{
                items: { user_id: string; name: string; email: string; role: string }[];
              }>("/v1/members")
            ).items
          }
          canInvite={admin}
        />
      );
    case "pipelines":
      return (
        <PipelinesSettings
          pipelines={(await apiGet<{ items: PipelineTemplate[] }>("/v1/pipelines")).items}
          canEdit={admin}
        />
      );
    case "automation": {
      const [rules, options] = await Promise.all([
        apiGet<{ items: AutomationRule[] }>("/v1/automation-rules?scope=org"),
        admin ? apiGet<RuleOptions>("/v1/automation-rules/options") : null,
      ]);
      return <RulesView rules={rules.items} options={options} jobId={null} canEdit={admin} />;
    }
    case "fields": {
      const [fields, proposed] = await Promise.all([
        apiGet<{ items: CustomField[] }>(`/v1/custom-fields?scope=org&inactive=${admin}`),
        apiTry<{ items: ProposedValue[] }>("/v1/custom-fields/proposed"),
      ]);
      return (
        <div className="flex flex-col gap-6">
          <FieldsManager fields={fields.items} jobId={null} canEdit={admin} />
          <ProposedValues initial={proposed?.items ?? []} />
        </div>
      );
    }
    case "reasons":
      return (
        <ReasonsSettings
          initial={(await apiGet<{ items: Reason[] }>("/v1/rejection-reasons")).items}
          canEdit={admin}
        />
      );
    case "holidays": {
      const data = await apiGet<{ jalali_year: number; items: Holiday[] }>(
        `/v1/holidays${year && /^\d{4}$/.test(year) ? `?year=${year}` : ""}`,
      );
      return (
        <HolidaysSettings
          key={data.jalali_year}
          year={data.jalali_year}
          items={data.items}
          canEdit={admin}
        />
      );
    }
    case "feeds":
      return <FeedsSettings overview={await apiGet<FeedOverview>("/v1/feeds")} canEdit={admin} />;
    case "companion":
      return <CompanionSettings coreUrl={env.issuerUrl} manager={admin} />;
    case "plan": {
      const [jobs, members] = await Promise.all([
        apiTry<{ total: number }>("/v1/jobs?status=active&limit=1"),
        apiTry<{ items: unknown[] }>("/v1/members"),
      ]);
      return (
        <PlanSettings
          me={me}
          counts={{ active_jobs: jobs?.total ?? null, seats: members?.items.length ?? null }}
          billingUrl={
            admin
              ? `${env.issuerUrl}/orgs/${encodeURIComponent(me.org.id)}/billing?product=kadr`
              : null
          }
        />
      );
    }
    case "templates": {
      const tab = kind === "jobs" || kind === "offers" ? kind : "messages";
      return (
        <div className="flex flex-col gap-5">
          <TemplateTabs current={tab} />
          {tab === "jobs" ? (
            <JobTemplatesSettings
              templates={(await apiGet<{ items: JobTemplate[] }>("/v1/job-templates")).items}
            />
          ) : tab === "offers" ? (
            <OfferTemplatesSettings
              templates={(await apiGet<{ items: OfferTemplate[] }>("/v1/offer-templates")).items}
              canEdit={admin}
            />
          ) : (
            <TemplatesSettings
              templates={(await apiGet<{ items: Template[] }>("/v1/message-templates")).items}
            />
          )}
        </div>
      );
    }
    case "structure": {
      const [departments, locations] = await Promise.all([
        apiGet<{ items: { id: string; name: string }[] }>("/v1/departments"),
        apiGet<{
          items: {
            id: string;
            name: string;
            city: string;
            address: string | null;
            map_url: string | null;
          }[];
        }>("/v1/locations"),
      ]);
      return (
        <StructureSettings
          departments={departments.items}
          locations={locations.items}
          canEdit={admin}
        />
      );
    }
    case "privacy": {
      const [retention, dsr] = await Promise.all([
        apiTry<{ rejected_months: number; pool_months: number; hired_export_days: number }>(
          "/v1/privacy/retention-policy",
        ),
        apiTry<{
          items: {
            id: string;
            kind: string;
            status: string;
            due_at: string;
            candidates: number;
            created_at: string;
          }[];
        }>("/v1/privacy/dsr"),
      ]);
      return (
        <PrivacySettings
          retention={retention}
          dsr={dsr?.items ?? []}
          canEdit={admin && retention !== null}
        />
      );
    }
    case "webhooks": {
      const subs = admin
        ? await apiTry<{ items: { id: string; url: string; events: string[]; status: string }[] }>(
            "/v1/webhooks",
          )
        : null;
      return <WebhooksSettings subscriptions={subs?.items ?? []} />;
    }
    default:
      notFound();
  }
}
