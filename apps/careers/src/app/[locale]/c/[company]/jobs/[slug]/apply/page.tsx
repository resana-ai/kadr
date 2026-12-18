import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Link, redirect } from "@/i18n/navigation";
import { readFresh } from "@/lib/api";
import type { ApplyContext } from "@/lib/apply";
import { jobTitle, orgName } from "@/lib/localize";
import { loadJob } from "@/lib/site";
import type { Locale, TextChallenge } from "@/lib/types";
import { ApplyForm } from "./apply-form";

type Params = Promise<{ locale: string; company: string; slug: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale: raw, company, slug } = await params;
  const locale = raw as Locale;
  const job = await loadJob(company, slug);
  const t = await getTranslations({ locale, namespace: "apply" });
  return { title: `${t("title", { title: jobTitle(job, locale) })} · ${orgName(job.org, locale)}`, robots: { index: false } };
}

export default async function ApplyPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw, company, slug } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const query = await searchParams;
  const job = await loadJob(company, slug);
  if (job.status !== "open") redirect({ href: `/c/${company}/jobs/${slug}`, locale });
  const t = await getTranslations({ locale });
  const challenge = await readFresh<TextChallenge>(`/captcha?mode=text&locale=${locale}`).catch(() => null);
  const context: ApplyContext = {
    jobId: job.id,
    company,
    slug,
    locale,
    questions: job.form.questions,
    required: job.form.fields.filter((field) => field.required).map((field) => field.key),
    tracking: typeof query.t === "string" && /^[\w-]{3,40}$/.test(query.t) ? query.t : "",
    referral: typeof query.ref === "string" && /^[\w-]{3,40}$/.test(query.ref) ? query.ref : "",
  };
  return (
    <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-12">
      <Link href={`/c/${company}/jobs/${slug}`} dir="auto" className="inline-flex min-h-11 items-center text-sm text-muted hover:text-fg">
        {jobTitle(job, locale)}
      </Link>
      <h1 className="mt-3 text-balance text-3xl font-bold tracking-tight">{t("apply.title", { title: `\u2068${jobTitle(job, locale)}\u2069` })}</h1>
      <p className="mt-2 text-muted">{t("apply.lead")}</p>
      {job.resana_url ? (
        <div className="mt-6 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface p-4">
          <a href={job.resana_url} className="inline-flex h-10 items-center rounded-control border border-line px-4 text-sm font-medium hover:bg-surface-2">
            {t("job.applyWithResana")}
          </a>
          <span className="text-sm text-muted">{t("job.orApplyHere")}</span>
        </div>
      ) : null}
      <div className="mt-8">
        <ApplyForm context={context} fields={job.form.fields} challenge={challenge} />
      </div>
    </div>
  );
}
