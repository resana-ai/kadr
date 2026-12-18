import { Check, FileDown, X } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Notice } from "@/components/notice";
import { SubmitButton } from "@/components/submit-button";
import { maybe, readFresh } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { formatToman } from "@resana/ui/jalali";
import { flash, loadPortal } from "@/lib/portal";
import type { Locale, PortalOffer } from "@/lib/types";
import { acceptOffer, declineOffer, sendOfferCode } from "../actions";

type Params = Promise<{ locale: string; token: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

function documentFrame(html: string, locale: Locale): string {
  const dir = locale === "fa" ? "rtl" : "ltr";
  return `<!doctype html><html dir="${dir}"><head><meta charset="utf-8"><style>body{font-family:Vazirmatn,Sora,system-ui,sans-serif;line-height:1.9;color:#0b1020;margin:24px;font-size:15px}h1,h2{line-height:1.4}table{border-collapse:collapse}td,th{padding:4px 8px;border:1px solid #e5e1d8}</style></head><body>${html}</body></html>`;
}

export default async function OfferPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw, token } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const loaded = await loadPortal(token);
  if (!loaded.ok) return null;
  const [offer, t, query] = await Promise.all([maybe(readFresh<PortalOffer>(`/applications/${token}/offer`)), getTranslations({ locale }), searchParams]);
  const { done, error } = flash(query);
  const otp = typeof query.otp === "string" ? query.otp.slice(0, 80) : "";
  const dest = typeof query.dest === "string" ? query.dest.slice(0, 80) : "";
  const portal = { token, locale };
  if (!offer) return <Notice tone="info">{t("errors.offer-closed")}</Notice>;
  return (
    <div className="grid gap-6">
      {done && t.has(`portal.done.${done}`) ? <Notice tone="success">{t(`portal.done.${done}`, { destination: dest })}</Notice> : null}
      {otp && !error ? <Notice tone="info">{t("portal.done.codeSent", { destination: dest })}</Notice> : null}
      {error ? <Notice tone="error">{t.has(`errors.${error}`) ? t(`errors.${error}`) : t("errors.generic")}</Notice> : null}
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">{t("offer.title")}</h1>
          {offer.status === "sent" ? <p className="mt-1 text-sm text-muted">{t("offer.expires", { date: formatDateTime(offer.expires_at, locale) })}</p> : null}
        </div>
        {offer.document_url ? (
          <a href={offer.document_url} className="inline-flex h-10 items-center gap-2 rounded-control border border-line bg-surface px-4 text-sm font-medium hover:bg-surface-2" rel="noopener noreferrer">
            <FileDown className="size-4" aria-hidden />
            {t("offer.document")}
          </a>
        ) : null}
      </div>
      <dl className="grid gap-3 sm:grid-cols-2">
        <div className="surface-card p-4">
          <dt className="text-xs text-muted">{t("offer.salary")}</dt>
          <dd className="mt-1 text-xl font-bold">{formatToman(offer.salary.amount, locale)}</dd>
        </div>
        {offer.start_date ? (
          <div className="surface-card p-4">
            <dt className="text-xs text-muted">{t("offer.startDate")}</dt>
            <dd className="mt-1 text-xl font-bold">{formatDate(offer.start_date, locale)}</dd>
          </div>
        ) : null}
      </dl>
      {offer.html ? (
        <iframe title={t("offer.title")} sandbox="" srcDoc={documentFrame(offer.html, locale)} className="h-[520px] w-full rounded-xl border border-line bg-white" />
      ) : null}
      {offer.status !== "sent" ? (
        <Notice tone="info">{t(`offer.status.${offer.status}`)}</Notice>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <section className="surface-card grid content-start gap-3 p-5">
            <h2 className="font-bold"><Check aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("offer.accept")}</h2>
            <p className="text-sm text-muted">{t("offer.acceptLead", { destination: dest || offer.otp_destination || "—" })}</p>
            {otp ? (
              <form action={acceptOffer.bind(null, portal)} className="grid gap-3">
                <input type="hidden" name="otp_id" value={otp} />
                <input type="hidden" name="dest" value={dest} />
                <label className="grid gap-1 text-sm">
                  <span>{t("offer.code")}</span>
                  <input name="code" inputMode="numeric" autoComplete="one-time-code" required minLength={4} maxLength={8} dir="ltr" className="h-12 rounded-control border border-line bg-surface px-3 text-center text-xl tracking-[0.5em]" />
                </label>
                <label className="flex items-start gap-2 text-sm">
                  <input type="checkbox" name="onboarding_consent" value="yes" className="mt-1 size-4 shrink-0" />
                  <span>{t("offer.onboardingConsent")}</span>
                </label>
                <SubmitButton>{t("offer.confirm")}</SubmitButton>
              </form>
            ) : (
              <form action={sendOfferCode.bind(null, portal)}>
                <SubmitButton>{t("offer.sendCode")}</SubmitButton>
              </form>
            )}
          </section>
          <section className="surface-card grid content-start gap-3 p-5">
            <h2 className="font-bold"><X aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("offer.decline")}</h2>
            <form action={declineOffer.bind(null, portal)} className="grid gap-3">
              <label className="grid gap-1 text-sm">
                <span>{t("offer.declineReason")}</span>
                <select name="reason_code" className="h-10 rounded-control border border-line bg-surface px-3">
                  <option value="">—</option>
                  {offer.decline_reasons.map((reason) => (
                    <option key={reason.code} value={reason.code}>
                      {t.has(`offer.reasons.${reason.code}`) ? t(`offer.reasons.${reason.code}`) : reason.label}
                    </option>
                  ))}
                </select>
              </label>
              <SubmitButton variant="outline">{t("offer.declineSubmit")}</SubmitButton>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
