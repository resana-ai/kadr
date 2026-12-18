import { Download, Mail, ShieldCheck, Trash2, UserRound } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Notice } from "@/components/notice";
import { SubmitButton } from "@/components/submit-button";
import { flash, loadPortal } from "@/lib/portal";
import type { Locale } from "@/lib/types";
import { requestData, selfIdentify, updateContact } from "../actions";

type Params = Promise<{ locale: string; token: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

const GENDERS = ["woman", "man", "non_binary", "prefer_not"] as const;
const AGES = ["under_25", "25_34", "35_44", "45_54", "55_plus", "prefer_not"] as const;
const inputClass = "h-10 w-full rounded-control border border-line bg-surface px-3 text-sm";

export default async function PrivacyPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw, token } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const [loaded, t, query] = await Promise.all([loadPortal(token), getTranslations({ locale }), searchParams]);
  if (!loaded.ok) return null;
  const status = loaded.status;
  const { done, error } = flash(query);
  const otp = typeof query.otp === "string" ? query.otp.slice(0, 80) : "";
  const dest = typeof query.dest === "string" ? query.dest.slice(0, 80) : "";
  const kind = query.kind === "delete" ? "delete" : "export";
  const portal = { token, locale };
  return (
    <div className="grid gap-6">
      {done && t.has(`portal.done.${done}`) ? <Notice tone="success">{t(`portal.done.${done}`, { destination: dest })}</Notice> : null}
      {otp && !error && !done ? <Notice tone="info">{t("portal.done.codeSent", { destination: dest })}</Notice> : null}
      {error ? <Notice tone="error">{t.has(`errors.${error}`) ? t(`errors.${error}`) : t("errors.generic")}</Notice> : null}
      <h1 className="text-2xl font-bold tracking-tight">{t("privacy.title")}</h1>

      <section className="surface-card grid gap-4 p-5" aria-labelledby="contact">
        <h2 id="contact" className="font-bold"><Mail aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("privacy.contact")}</h2>
        <form action={updateContact.bind(null, portal)} className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm">
            <span>{t("privacy.email")}</span>
            <input name="email" type="email" dir="ltr" autoComplete="email" className={inputClass} />
          </label>
          <label className="grid gap-1 text-sm">
            <span>{t("privacy.phone")}</span>
            <input name="phone" type="tel" dir="ltr" autoComplete="tel" className={inputClass} />
          </label>
          <label className="grid gap-1 text-sm sm:col-span-2">
            <span>{t("privacy.resume")}</span>
            <input name="resume" type="file" accept=".pdf,.doc,.docx,.rtf,image/*" className="text-sm" />
          </label>
          <SubmitButton className="w-fit">{t("privacy.save")}</SubmitButton>
        </form>
      </section>

      <section className="surface-card grid gap-4 p-5" aria-labelledby="self-id">
        <h2 id="self-id" className="font-bold"><UserRound aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("privacy.selfId")}</h2>
        <p className="text-sm text-muted">{t("privacy.selfIdLead")}</p>
        {status.self_id_open ? (
          <form action={selfIdentify.bind(null, portal)} className="grid gap-3 sm:grid-cols-2">
            <label className="grid gap-1 text-sm">
              <span>{t("privacy.gender")}</span>
              <select name="gender" className={inputClass} defaultValue="">
                <option value="">—</option>
                {GENDERS.map((g) => <option key={g} value={g}>{t(`privacy.genders.${g}`)}</option>)}
              </select>
            </label>
            <label className="grid gap-1 text-sm">
              <span>{t("privacy.ageBand")}</span>
              <select name="age_band" className={inputClass} defaultValue="">
                <option value="">—</option>
                {AGES.map((a) => <option key={a} value={a}>{t(`privacy.ages.${a}`)}</option>)}
              </select>
            </label>
            <SubmitButton variant="outline" className="w-fit">{t("privacy.selfIdSubmit")}</SubmitButton>
          </form>
        ) : (
          <p className="text-sm font-medium">{t("privacy.selfIdDone")}</p>
        )}
      </section>

      <section className="surface-card grid gap-4 p-5" aria-labelledby="data">
        <h2 id="data" className="font-bold"><ShieldCheck aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("privacy.data")}</h2>
        <p className="text-sm text-muted">{t("privacy.dataLead")}</p>
        {otp ? (
          <form action={requestData.bind(null, portal)} className="flex flex-wrap items-end gap-3">
            <input type="hidden" name="kind" value={kind} />
            <input type="hidden" name="otp_id" value={otp} />
            <label className="grid gap-1 text-sm">
              <span>{t("privacy.code")}</span>
              <input name="code" inputMode="numeric" autoComplete="one-time-code" required dir="ltr" className={`${inputClass} w-40 text-center tracking-[0.4em]`} />
            </label>
            <SubmitButton variant={kind === "delete" ? "danger" : "brand"}>{t("privacy.confirm")}</SubmitButton>
          </form>
        ) : (
          <div className="flex flex-wrap gap-3">
            <form action={requestData.bind(null, portal)}>
              <input type="hidden" name="kind" value="export" />
              <SubmitButton variant="outline">
                <Download className="size-4" aria-hidden />
                {t("privacy.export")}
              </SubmitButton>
            </form>
            <form action={requestData.bind(null, portal)}>
              <input type="hidden" name="kind" value="delete" />
              <SubmitButton variant="outline">
                <Trash2 className="size-4" aria-hidden />
                {t("privacy.delete")}
              </SubmitButton>
            </form>
          </div>
        )}
      </section>
    </div>
  );
}
