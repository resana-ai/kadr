import { ArrowLeft, ArrowRight, Building2, MapPin } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";
import { salaryText } from "@/lib/format";
import { jobTitle } from "@/lib/localize";
import type { JobCard as Job, Locale } from "@/lib/types";

export async function JobCard({ job, company, locale }: { job: Job; company: string; locale: Locale }) {
  const t = await getTranslations({ locale });
  const salary = salaryText(job.salary, locale, t("common.perMonth"));
  const Arrow = locale === "fa" ? ArrowLeft : ArrowRight;
  const meta = [
    job.department,
    job.employment_type && t.has(`labels.employment.${job.employment_type}`) ? t(`labels.employment.${job.employment_type}`) : null,
    job.remote_type ? t(`labels.remote.${job.remote_type}`) : null,
  ].filter(Boolean);
  return (
    <Link
      href={`/c/${company}/jobs/${job.slug}`}
      className="group flex items-center gap-4 rounded-xl border border-line bg-surface p-4 transition-[border-color,box-shadow,transform] hover:-translate-y-0.5 hover:border-brand/40 hover:shadow-soft sm:p-5"
    >
      <div className="min-w-0 flex-1">
        <h3 dir="auto" className="wrap-anywhere text-base font-bold sm:text-lg">{jobTitle(job, locale)}</h3>
        <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
          {job.city ? (
            <span className="inline-flex items-center gap-1">
              <MapPin className="size-3.5" aria-hidden />
              {job.city}
            </span>
          ) : null}
          {meta.length ? (
            <span className="inline-flex items-center gap-1">
              <Building2 className="size-3.5" aria-hidden />
              {meta.join(" · ")}
            </span>
          ) : null}
          {salary ? <span className="font-medium text-fg">{salary}</span> : null}
        </div>
      </div>
      <Arrow className="size-5 shrink-0 text-muted transition-transform group-hover:text-brand group-hover:-translate-x-0.5 rtl:group-hover:translate-x-0.5" aria-hidden />
    </Link>
  );
}
