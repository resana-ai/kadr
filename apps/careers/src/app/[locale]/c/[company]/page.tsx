import { Briefcase, ChevronDown, CircleHelp, Gift, Sparkles, Users } from "lucide-react";
import type { Metadata } from "next";
import type { ReactNode } from "react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { JobCard } from "@/components/job-card";
import { Notice } from "@/components/notice";
import { OrgMark } from "@/components/org-mark";
import { env } from "@/lib/env";
import { localePrefix, orgName, pick, pickList } from "@/lib/localize";
import { loadJobs, loadSite } from "@/lib/site";
import type { Locale } from "@/lib/types";

type Params = Promise<{ locale: string; company: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

function one(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value)?.slice(0, 120) ?? "";
}

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale: raw, company } = await params;
  const locale = raw as Locale;
  const site = await loadSite(company);
  const t = await getTranslations({ locale, namespace: "meta" });
  const name = orgName(site.org, locale);
  const title = t("careersAt", { org: name });
  const description = pick(site.config.intro, locale) || t("description");
  return {
    title,
    description,
    alternates: {
      canonical: `${localePrefix(locale)}/c/${company}`,
      languages: { en: `${env.publicUrl}/c/${company}`, fa: `${env.publicUrl}/fa/c/${company}`, "x-default": `${env.publicUrl}/c/${company}` },
    },
    openGraph: { title, description, type: "website", locale: locale === "fa" ? "fa_IR" : "en_US", images: site.org.logo_url ? [site.org.logo_url] : [] },
  };
}

export default async function CompanyHome({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw, company } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const query = await searchParams;
  const preview = one(query.preview);
  const filters = { city: one(query.city), department: one(query.department), employment_type: one(query.employment_type) };
  const [site, jobs, t] = await Promise.all([loadSite(company, preview || undefined), loadJobs(company, filters), getTranslations({ locale })]);
  const config = site.config;
  const sections = config.sections?.length ? config.sections : ["intro", "benefits", "jobs", "faq"];
  const name = orgName(site.org, locale);
  const headline = pick(config.headline, locale) || t("meta.careersAt", { org: name });
  const intro = pick(config.intro, locale);
  const benefits = pickList(config.benefits, locale);
  const faq = (config.faq ?? []).map((item) => ({ q: pick(item.q, locale), a: pick(item.a, locale) })).filter((item) => item.q && item.a);
  const team = config.team ?? [];
  const filtered = Boolean(filters.city || filters.department || filters.employment_type);
  const selectClass = "h-11 w-full rounded-control border border-line bg-surface px-3 text-sm";

  const blocks: Record<string, ReactNode> = {
    intro: null,
    benefits: benefits.length ? (
      <section key="benefits" aria-labelledby="benefits" className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <h2 id="benefits" className="text-2xl font-bold"><Gift aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("site.benefits")}</h2>
        <ul className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {benefits.map((benefit) => (
            <li key={benefit} className="flex items-start gap-3 rounded-xl border border-line bg-surface p-4">
              <Sparkles className="mt-0.5 size-5 shrink-0 text-brand" aria-hidden />
              <span>{benefit}</span>
            </li>
          ))}
        </ul>
      </section>
    ) : null,
    team: team.length ? (
      <section key="team" aria-labelledby="team" className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <h2 id="team" className="text-2xl font-bold"><Users aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("site.team")}</h2>
        <ul className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
          {team.map((member) => (
            <li key={member.name} className="flex flex-col items-center gap-2 text-center">
              <OrgMark name={member.name} logo={member.photo_url ?? null} size={72} className="rounded-full" />
              <span className="font-semibold">{member.name}</span>
              <span className="text-sm text-muted">{pick(member.role, locale)}</span>
            </li>
          ))}
        </ul>
      </section>
    ) : null,
    jobs: (
      <section key="jobs" id="jobs" aria-labelledby="open-roles" className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="open-roles" className="text-2xl font-bold"><Briefcase aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("site.openRoles")}</h2>
            <p className="mt-1 text-sm text-muted">{t("site.rolesCount", { count: jobs.total })}</p>
          </div>
        </div>
        {jobs.total > 0 ? (
          <form method="get" action="#jobs" className="mt-5 grid gap-3 rounded-xl border border-line bg-surface-2 p-4 sm:grid-cols-[1fr_1fr_1fr_auto]">
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted">{t("site.city")}</span>
              <select name="city" defaultValue={filters.city} className={selectClass}>
                <option value="">{t("site.any")}</option>
                {jobs.facets.cities.map((city) => <option key={city} value={city}>{city}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted">{t("site.department")}</span>
              <select name="department" defaultValue={filters.department} className={selectClass}>
                <option value="">{t("site.any")}</option>
                {jobs.facets.departments.map((dep) => <option key={dep} value={dep}>{dep}</option>)}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-muted">{t("site.employmentType")}</span>
              <select name="employment_type" defaultValue={filters.employment_type} className={selectClass}>
                <option value="">{t("site.any")}</option>
                {jobs.facets.employment_types.map((kind) => (
                  <option key={kind} value={kind}>{t.has(`labels.employment.${kind}`) ? t(`labels.employment.${kind}`) : kind}</option>
                ))}
              </select>
            </label>
            <div className="flex items-end gap-2">
              <button type="submit" className="btn-brand h-11 px-4 text-sm">{t("site.apply")}</button>
              {filtered ? <a href="?#jobs" className="inline-flex h-11 items-center px-2 text-sm text-muted hover:text-fg">{t("site.clear")}</a> : null}
            </div>
          </form>
        ) : null}
        {jobs.items.length ? (
          <ul className="mt-5 grid gap-3">
            {jobs.items.map((job) => (
              <li key={job.id}>
                <JobCard job={job} company={company} locale={locale} />
              </li>
            ))}
          </ul>
        ) : (
          <div className="mt-6 rounded-xl border border-dashed border-line p-8 text-center">
            <p className="font-semibold">{filtered ? t("site.noMatches") : t("site.noJobsTitle")}</p>
            {!filtered ? <p className="mt-1 text-sm text-muted">{t("site.noJobsBody")}</p> : null}
          </div>
        )}
      </section>
    ),
    faq: faq.length ? (
      <section key="faq" aria-labelledby="faq" className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
        <h2 id="faq" className="text-2xl font-bold"><CircleHelp aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("site.faq")}</h2>
        <div className="mt-6 divide-y divide-line rounded-xl border border-line bg-surface">
          {faq.map((item) => (
            <details key={item.q} className="group px-5 py-4">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-3 font-semibold">
                {item.q}
                <ChevronDown className="size-4 shrink-0 text-muted transition-transform group-open:rotate-180" aria-hidden />
              </summary>
              <p className="mt-3 text-muted">{item.a}</p>
            </details>
          ))}
        </div>
      </section>
    ) : null,
  };

  return (
    <>
      {preview ? (
        <div className="mx-auto max-w-5xl px-4 pt-4 sm:px-6">
          <Notice tone="info">{t("site.preview")}</Notice>
        </div>
      ) : null}
      <section className="border-b border-line bg-surface">
        <div className="mx-auto max-w-5xl px-4 py-14 sm:px-6 sm:py-20">
          <h1 className="max-w-3xl text-3xl font-bold leading-tight tracking-tight sm:text-5xl">{headline}</h1>
          {intro && sections.includes("intro") ? <p className="mt-5 max-w-2xl text-lg text-muted">{intro}</p> : null}
          <a href="#jobs" className="btn-brand mt-8 h-11 px-5">
            {t("site.openRoles")} · {t("site.rolesCount", { count: jobs.total })}
          </a>
        </div>
      </section>
      {sections.filter((key) => key !== "intro").map((key) => blocks[key] ?? null)}
    </>
  );
}
