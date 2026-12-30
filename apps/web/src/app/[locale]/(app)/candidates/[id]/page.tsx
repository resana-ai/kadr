import { Badge } from "@resana/ui/badge";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Avatar, EmptyState } from "@resana/ui/feedback";
import { formatDate } from "@resana/ui/jalali";
import { AlertTriangle, BriefcaseBusiness, FileText, Link2, Mail, MapPin, Phone, Sparkles } from "lucide-react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { ApiError } from "@/lib/api/problem";
import { getLocale, getTranslations } from "next-intl/server";
import { ApplicationStatusBadge, BandBadge } from "@/components/chips";
import { ContactReview } from "@/components/candidates/contact-review";
import { ResumeReview } from "@/components/candidates/resume-review";
import { WorkHistory } from "@/components/candidates/work-history";
import { ExportButton } from "@/components/candidates/export-button";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import { needsReview } from "@/lib/contact-review";
import { stageName } from "@/lib/format";
import type { CandidateDetail, Me } from "@/lib/types";

type Params = Promise<{ locale: string; id: string }>;

async function readCandidate(id: string) {
  if (!/^[A-Za-z0-9_-][A-Za-z0-9_.:@-]{0,254}$/.test(id)) notFound();
  try {
    return await apiGet<CandidateDetail>(`/v1/candidates/${encodeURIComponent(id)}`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) return null;
    throw error;
  }
}

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { id } = await params;
  const candidate = await readCandidate(id);
  return { title: candidate?.name ?? (await getTranslations("candidates"))("title") };
}

function LowConfidence({ show, label }: { show: boolean; label: string }) {
  if (!show) return null;
  return (
    <span title={label} className="inline-flex text-copper-700 dark:text-copper">
      <AlertTriangle className="size-3.5" aria-hidden />
      <span className="sr-only">{label}</span>
    </span>
  );
}

export default async function CandidatePage({ params }: { params: Params }) {
  const { id } = await params;
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("candidates");
  const nav = await getTranslations("nav");
  const [candidate, me] = await Promise.all([readCandidate(id), apiGet<Me>("/v1/me")]);
  if (!candidate) {
    return (
      <EmptyState art="people"
        title={locale === "fa" ? "این پرونده در دسترس شما نیست" : "You can’t view this profile"}
        description={locale === "fa"
          ? "ممکن است دسترسی تیم تغییر کرده باشد یا بررسی بی‌نام باشد. درخواست‌های در دسترس را در صندوق ورودی ببینید."
          : "Team access may have changed, or the application may be under anonymous review. Open your inbox to see available applications."}
        action={
          <Link href="/applications" className="btn-primary inline-flex min-h-11 items-center rounded-lg px-4">
            {locale === "fa" ? "صندوق ورودی" : "Open applicant inbox"}
          </Link>
        }
      />
    );
  }
  const profile = candidate.profile ?? {};
  const low = (key: string) => Boolean(candidate.field_sources?.[`profile.${key}`]?.low_confidence);
  const skills = Array.isArray(profile.skills) ? profile.skills.filter((s) => typeof s === "string" && s.trim()) : [];
  const languages = Array.isArray(profile.languages) ? profile.languages.filter((s) => typeof s === "string" && s.trim()) : [];
  const hasProfile = Boolean(skills.length || languages.length || profile.education || profile.years_experience);
  const hasHistory = Array.isArray(profile.experience) && profile.experience.length > 0;
  const isAdmin = me.role === "owner" || me.role === "admin";
  const canReview = me.user.actor_type === "user" && (isAdmin || me.role === "recruiter");
  const checkEmail = candidate.emails.length > 0 && needsReview(candidate.field_sources, "email");
  const checkPhone = candidate.phones.length > 0 && needsReview(candidate.field_sources, "phone");
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        crumbs={[{ href: "/candidates", label: nav("candidates") }]}
        title={
          <span className="flex items-center gap-4">
            <Avatar name={candidate.name} size={56} />
            <span className="min-w-0">
              <span className="block truncate">{candidate.name}</span>
              {candidate.name_latin && candidate.name_latin !== candidate.name ? (
                <span className="block truncate text-base font-medium text-muted">{candidate.name_latin}</span>
              ) : null}
            </span>
          </span>
        }
        description={
          <span className="flex flex-wrap items-center gap-x-4 gap-y-1">
            {candidate.headline ? <span>{candidate.headline}</span> : null}
            {candidate.city ? (
              <span className="inline-flex items-center gap-1">
                <MapPin className="size-4" strokeWidth={1.75} aria-hidden />
                {candidate.city}
              </span>
            ) : null}
            <span className="text-sm">{t("since", { date: formatDate(candidate.created_at, locale) })}</span>
          </span>
        }
        actions={isAdmin ? <ExportButton candidateId={candidate.id} /> : null}
      />

      <div className="flex flex-wrap gap-2">
        {candidate.talent_pool_opt_in ? <Badge tone="success">{t("talentPool")}</Badge> : null}
        {candidate.resana_user_id ? <Badge tone="violet">{t("resanaProfile")}</Badge> : null}
        {candidate.tags.map((tag) => (
          <Badge key={tag} tone="neutral">
            {tag}
          </Badge>
        ))}
      </div>

      <ResumeReview
        sources={candidate.field_sources}
        anonymous={false}
        emailVisible={candidate.emails.length > 0}
        phoneVisible={candidate.phones.length > 0}
      />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div className="flex flex-col gap-6">
          <Card>
            <div id="applications" className="scroll-mt-24" />
            <CardHeader title={t("applicationsTitle")} icon={<BriefcaseBusiness className="size-4" strokeWidth={1.75} />} />
            {candidate.applications.length === 0 ? (
              <CardBody className="text-sm text-muted">{t("noApplications")}</CardBody>
            ) : (
              <ul className="divide-y divide-line">
                {candidate.applications.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                    <div className="min-w-0 flex-[1_0_100%] sm:flex-[1_1_15rem]">
                      <p className="font-bold [overflow-wrap:anywhere]">{locale === "en" ? a.job_title_en || a.job_title : a.job_title}</p>
                      <p className="mt-0.5 text-sm text-muted">
                        {stageName({ name: a.stage, name_en: a.stage_en }, locale)} · {t("appliedOn", { date: formatDate(a.applied_at, locale) })}
                      </p>
                    </div>
                    <BandBadge band={a.band} />
                    <ApplicationStatusBadge status={a.status} />
                    <Link href={`/jobs/${a.job_id}/pipeline?app=${a.id}`} className="inline-flex min-h-11 items-center text-sm font-medium text-accent hover:underline">
                      {t("openInPipeline")}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <CardHeader title={t("profile")} icon={<Sparkles className="size-4" strokeWidth={1.75} />} />
            <CardBody>
              {hasProfile ? (
                <dl className="grid gap-5 sm:grid-cols-2">
                  {skills.length ? (
                    <div className="sm:col-span-2">
                      <dt className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted">
                        {t("skills")}
                        <LowConfidence show={low("skills")} label={t("lowConfidence")} />
                      </dt>
                      <dd className="flex flex-wrap gap-1.5">
                        {skills.map((skill) => (
                          <Badge key={skill} tone="sky">
                            {skill}
                          </Badge>
                        ))}
                      </dd>
                    </div>
                  ) : null}
                  {profile.years_experience ? (
                    <div>
                      <dt className="flex items-center gap-1.5 text-xs font-medium text-muted">
                        {t("experience")}
                        <LowConfidence show={low("years_experience")} label={t("lowConfidence")} />
                      </dt>
                      <dd className="mt-1 font-bold">{t("years", { count: Number(profile.years_experience) })}</dd>
                    </div>
                  ) : null}
                  {profile.education ? (
                    <div>
                      <dt className="flex items-center gap-1.5 text-xs font-medium text-muted">
                        {t("education")}
                        <LowConfidence show={low("education")} label={t("lowConfidence")} />
                      </dt>
                      <dd className="mt-1 font-medium">{String(profile.education)}</dd>
                    </div>
                  ) : null}
                  {languages.length ? (
                    <div className="sm:col-span-2">
                      <dt className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted">
                        {t("languages")}
                        <LowConfidence show={low("languages")} label={t("lowConfidence")} />
                      </dt>
                      <dd className="flex flex-wrap gap-1.5">
                        {languages.map((lang) => (
                          <Badge key={lang} tone="neutral">
                            {lang}
                          </Badge>
                        ))}
                      </dd>
                    </div>
                  ) : null}
                </dl>
              ) : !hasHistory ? <p className="text-sm text-muted">{t("noProfile")}</p> : null}
              {hasHistory ? (
                <div className={hasProfile ? "mt-5 border-t border-line pt-5" : undefined}>
                  <WorkHistory
                    entries={profile.experience}
                    source={candidate.field_sources?.["profile.experience"]}
                    hasApplication={candidate.applications.length > 0}
                  />
                </div>
              ) : null}
            </CardBody>
          </Card>
        </div>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title={t("contact")} icon={<Mail className="size-4" strokeWidth={1.75} />} />
            <CardBody className="flex flex-col gap-3 text-sm">
              {!checkEmail && !checkPhone && !candidate.emails.length && !candidate.phones.length && !candidate.links.length ? (
                <p className="text-muted">{t("noContactAvailable")}</p>
              ) : null}
              <div id="contact-review" className="scroll-mt-24" hidden={!checkEmail && !checkPhone}>
                {checkEmail || checkPhone ? (
                  <a href="#applications" className="inline-flex min-h-11 items-center font-semibold underline underline-offset-4">
                    {t("review.original")}
                  </a>
                ) : null}
              </div>
              {checkEmail ? (
                <ContactReview key={`email-${candidate.id}-${candidate.version}`} candidateId={candidate.id} version={candidate.version} kind="email" current={candidate.emails} editable={canReview} />
              ) : candidate.emails.map((email) => (
                <a key={email} href={`mailto:${email}`} dir="ltr" className="inline-flex min-h-11 min-w-0 items-center gap-2 [overflow-wrap:anywhere] hover:text-accent">
                  <Mail className="size-4 text-muted" strokeWidth={1.75} aria-hidden />
                  {email}
                </a>
              ))}
              {checkPhone ? (
                <ContactReview key={`phone-${candidate.id}-${candidate.version}`} candidateId={candidate.id} version={candidate.version} kind="phone" current={candidate.phones} editable={canReview} />
              ) : candidate.phones.map((phone) => (
                <a key={phone} href={`tel:${phone}`} dir="ltr" className="inline-flex min-h-11 min-w-0 items-center gap-2 [overflow-wrap:anywhere] hover:text-accent">
                  <Phone className="size-4 text-muted" strokeWidth={1.75} aria-hidden />
                  {phone}
                </a>
              ))}
              {candidate.links.length ? (
                <div className="mt-1 border-t border-line pt-3">
                  <p className="mb-2 text-xs font-medium text-muted">{t("links")}</p>
                  <ul className="flex flex-col gap-2">
                    {candidate.links.map((url) => (
                      <li key={url}>
                        <a href={url} target="_blank" rel="noreferrer noopener" dir="ltr" className="inline-flex max-w-full items-center gap-2 truncate hover:text-accent">
                          <Link2 className="size-4 shrink-0 text-muted" strokeWidth={1.75} aria-hidden />
                          <span className="truncate">{url.replace(/^https?:\/\//, "")}</span>
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title={t("files")} icon={<FileText className="size-4" strokeWidth={1.75} />} />
            {candidate.files.length === 0 ? (
              <CardBody className="text-sm text-muted">{t("noFiles")}</CardBody>
            ) : (
              <ul className="divide-y divide-line">
                {candidate.files.map((file) => (
                  <li key={file.id} className="flex items-center gap-3 px-5 py-3 text-sm">
                    <FileText className="size-4 shrink-0 text-muted" strokeWidth={1.75} aria-hidden />
                    <span className="min-w-0 flex-1 truncate" dir="auto">
                      {file.name}
                    </span>
                    <Badge tone={file.parse_status === "parsed" ? "success" : file.parse_status === "pending" ? "neutral" : "copper"}>
                      {t.has(`parse.${file.parse_status}`) ? t(`parse.${file.parse_status}`) : file.parse_status}
                    </Badge>
                    <span className="text-xs tabular-nums text-muted">{formatDate(file.created_at, locale)}</span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
