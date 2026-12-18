import { CalendarClock } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { redirect } from "@/i18n/navigation";
import { Notice } from "@/components/notice";
import { SubmitButton } from "@/components/submit-button";
import { readFresh } from "@/lib/api";
import { formatDate, formatTime } from "@resana/ui/jalali";
import { flash, loadPortal } from "@/lib/portal";
import type { Locale, Scheduling, Slot } from "@/lib/types";
import { bookSlot } from "../actions";

type Params = Promise<{ locale: string; token: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

function byDay(slots: Slot[], locale: Locale): [string, Slot[]][] {
  const groups = new Map<string, Slot[]>();
  for (const slot of slots) {
    const day = formatDate(slot.start, locale, { weekday: "long" });
    groups.set(day, [...(groups.get(day) ?? []), slot]);
  }
  return [...groups.entries()];
}

export default async function SchedulePage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw, token } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const loaded = await loadPortal(token);
  if (!loaded.ok) return null;
  const [scheduling, t, query] = await Promise.all([readFresh<Scheduling>(`/applications/${token}/slots`), getTranslations({ locale }), searchParams]);
  const { done, error } = flash(query);
  if (!scheduling.interview && !done && !error) {
    return redirect({ href: `/p/${token}`, locale });
  }
  const portal = { token, locale };
  return (
    <div className="grid gap-6">
      {done && t.has(`portal.done.${done}`) ? <Notice tone="success">{t(`portal.done.${done}`, { destination: "" })}</Notice> : null}
      {error ? <Notice tone="error">{t.has(`errors.${error}`) ? t(`errors.${error}`) : t("errors.generic")}</Notice> : null}
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{t("schedule.title")}</h1>
        <p className="mt-1 text-muted">{t("schedule.lead")}</p>
        {scheduling.interview ? <p className="mt-1 text-sm text-muted">{t("schedule.duration", { minutes: scheduling.interview.duration_min })}</p> : null}
      </div>
      {scheduling.expired ? (
        <Notice tone="info">{t("schedule.expired")}</Notice>
      ) : !scheduling.slots.length ? (
        <Notice tone="info">{t("schedule.none")}</Notice>
      ) : (
        <div className="grid gap-6">
          {byDay(scheduling.slots, locale).map(([day, slots]) => (
            <section key={day} aria-label={day}>
              <h2 className="mb-3 flex items-center gap-2 font-bold">
                <CalendarClock className="size-4 text-brand" aria-hidden />
                {day}
              </h2>
              <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                {slots.map((slot) => (
                  <li key={slot.id}>
                    <form action={bookSlot.bind(null, portal)}>
                      <input type="hidden" name="slot_id" value={slot.id} />
                      <SubmitButton variant="outline" className="w-full font-semibold tabular-nums">
                        <span dir="ltr">
                          {formatTime(slot.start, locale)}–{formatTime(slot.end, locale)}
                        </span>
                        <span className="sr-only">{t("schedule.pick")}</span>
                      </SubmitButton>
                    </form>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
