import { Briefcase, CalendarDays, MapPin, Users, Wallet } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { JobCard } from "@/components/job-card";
import { Markdown } from "@/components/markdown";
import { Notice } from "@/components/notice";
import { Link } from "@/i18n/navigation";
import { env } from "@/lib/env";
import { formatDate, salaryText } from "@/lib/format";
import { jobTitle, localePrefix, orgName } from "@/lib/localize";
import { loadJob } from "@/lib/site";
import type { Locale, PublicJob } from "@/lib/types";

type Params = Promise<{ locale: string; company: string; slug: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

function description(job: PublicJob, locale: Locale): string {
  return (locale === "en" ? job.description_en || job.description_fa : job.description_fa || job.description_en) ?? "";
}

function summary(text: string): string {
  return text.replace(/[#*>\-•]/g, " ").replace(/\s+/g, " ").trim().slice(0, 180);
}

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale: raw, company, slug } = await params;
  const locale = raw as Locale;
  const job = await loadJob(company, slug);
  const t = await getTranslations({ locale, namespace: "meta" });
  const title = t("jobAt", { title: jobTitle(job, locale), org: orgName(job.org, locale) });
  const desc = summary(description(job, locale));
  return {
    title,
    description: desc,
    robots: job.status === "closed" ? { index: false, follow: true } : undefined,
    alternates: {
      canonical: `${localePrefix(locale)}/c/${company}/jobs/${slug}`,
      languages: {
        en: `${env.publicUrl}/c/${company}/jobs/${slug}`,
        fa: `${env.publicUrl}/fa/c/${company}/jobs/${slug}`,
        "x-default": `${env.publicUrl}/c/${company}/jobs/${slug}`,
      },
    },
    openGraph: { title, description: desc, type: "article", locale: locale === "fa" ? "fa_IR" : "en_US", images: job.org.logo_url ? [job.org.logo_url] : [] },
  };
}

export default async function JobPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw, company, slug } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const query = await searchParams;
  const tracking = typeof query.t === "string" && /^[\w-]{3,40}$/.test(query.t) ? query.t : "";
  const referral = typeof query.ref === "string" && /^[\w-]{3,40}$/.test(query.ref) ? query.ref : "";
  const [job, t] = await Promise.all([loadJob(company, slug), getTranslations({ locale })]);
  const title = jobTitle(job, locale);
  const body = description(job, locale);
  const salary = salaryText(job.salary, locale, t("common.perMonth"));
  const applyQuery = new URLSearchParams({ ...(tracking ? { t: tracking } : {}), ...(referral ? { ref: referral } : {}) }).toString();
  const applyHref = `/c/${company}/jobs/${slug}/apply${applyQuery ? `?${applyQuery}` : ""}`;
  const jsonLd = job.json_ld
    ? {
        ...job.json_ld,
        title,
        description: body.replace(/\n/g, "<br>"),
        url: `${env.publicUrl}${localePrefix(locale)}/c/${company}/jobs/${slug}`,
        hiringOrganization: { ...(job.json_ld.hiringOrganization as Record<string, unknown>), name: orgName(job.org, locale) },
        inLanguage: locale,
      }
    : null;
  const facts = [
    { icon: MapPin, label: t("job.location"), value: [job.city, job.remote_type ? t(`labels.remote.${job.remote_type}`) : null].filter(Boolean).join(" · ") },
    { icon: Briefcase, label: t("site.employmentType"), value: job.employment_type && t.has(`labels.employment.${job.employment_type}`) ? t(`labels.employment.${job.employment_type}`) : job.employment_type },
    { icon: Wallet, label: t("job.salary"), value: salary },
    { icon: Users, label: t("site.department"), value: [job.department, job.headcount && job.headcount > 1 ? t("job.headcount", { count: job.headcount }) : null].filter(Boolean).join(" · ") },
    { icon: CalendarDays, label: t("job.posted"), value: job.published_at ? formatDate(job.published_at, locale) : null },
  ].filter((fact) => fact.value);

  return (
    <article className="mx-auto max-w-5xl px-4 py-8 sm:px-6 sm:py-12">
      {jsonLd ? <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd).replace(/</g, "\\u003c") }} /> : null}
      <a href={`${localePrefix(locale)}/c/${company}#jobs`} className="inline-flex min-h-11 items-center text-sm text-muted hover:text-fg">
        {t("common.allJobs")}
      </a>
      <div className="mt-4 grid gap-8 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0">
          <h1 dir="auto" className="text-3xl font-bold leading-tight tracking-tight sm:text-4xl">{title}</h1>
          <p dir="auto" className="mt-2 text-muted">{orgName(job.org, locale)}</p>
          {job.status === "closed" ? (
            <div className="mt-6">
              <Notice tone="info">
                <strong className="block">{t("job.closedTitle")}</strong>
                {t("job.closedBody")}
              </Notice>
              {job.other_jobs.length ? (
                <ul className="mt-4 grid gap-3">
                  {job.other_jobs.map((other) => (
                    <li key={other.id}>
                      <JobCard job={other} company={company} locale={locale} />
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : job.status === "paused" ? (
            <div className="mt-6">
              <Notice tone="info">
                <strong className="block">{t("job.pausedTitle")}</strong>
                {t("job.pausedBody")}
              </Notice>
            </div>
          ) : null}
          <Markdown text={body} className="prose-job mt-6 text-[15px] leading-8" />
        </div>
        <aside className="lg:sticky lg:top-6 lg:self-start">
          <div className="surface-card p-5">
            <h2 className="sr-only">{t("job.details")}</h2>
            <dl className="grid gap-4">
              {facts.map(({ icon: Icon, label, value }) => (
                <div key={label}>
                  <dt className="flex items-center gap-3 text-xs text-muted">
                    <Icon className="size-4 shrink-0 text-brand" aria-hidden />
                    {label}
                  </dt>
                  <dd className="ps-7 font-medium">{value}</dd>
                </div>
              ))}
            </dl>
            {job.status === "open" ? (
              <div className="mt-6 grid gap-3">
                <Link href={applyHref} className="btn-brand h-12 w-full text-base">
                  {t("job.applyNow")}
                </Link>
                {job.resana_url ? (
                  <a href={job.resana_url} className="inline-flex h-11 w-full items-center justify-center rounded-control border border-line bg-surface text-sm font-medium hover:bg-surface-2" title={t("job.applyWithResanaHint")}>
                    {t("job.applyWithResana")}
                  </a>
                ) : null}
              </div>
            ) : null}
          </div>
        </aside>
      </div>
      {job.status === "open" ? (
        <div className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-surface/95 p-3 backdrop-blur lg:hidden">
          <Link href={applyHref} className="btn-brand h-12 w-full text-base">
            {t("job.applyNow")}
          </Link>
        </div>
      ) : null}
    </article>
  );
}
