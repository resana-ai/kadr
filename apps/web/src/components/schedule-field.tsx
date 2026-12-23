"use client";

import { Button } from "@resana/ui/button";
import { DatePicker } from "@resana/ui/date-picker";
import { Select } from "@resana/ui/input";
import type { Locale } from "@resana/ui/jalali";
import { X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

const HOURS = Array.from({ length: 24 }, (_, i) => String(i).padStart(2, "0"));
const MINUTES = Array.from({ length: 12 }, (_, i) => String(i * 5).padStart(2, "0"));

export function ScheduleField({
  id,
  label,
  value,
  onChange,
}: {
  id?: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  const locale = useLocale() as Locale;
  const t = useTranslations("scheduleField");
  const [day = "", time = "09:00"] = value ? value.split("T") : [];
  const [hour = "09", minute = "00"] = time.split(":");
  const digits = new Intl.NumberFormat(locale === "fa" ? "fa-IR" : "en-US", { minimumIntegerDigits: 2 });
  const today = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Tehran" }).format(new Date());
  return (
    <div className="flex flex-col gap-2">
      <DatePicker
        id={id}
        locale={locale}
        label={label}
        min={today}
        value={day || null}
        onChange={(next) => onChange(`${next}T${hour}:${minute}`)}
      />
      {day ? (
        <div className="flex items-center gap-2">
          <div dir="ltr" className="grid flex-1 grid-cols-[1fr_auto_1fr] items-center gap-1.5">
            <Select aria-label={t("hour")} value={hour} onChange={(e) => onChange(`${day}T${e.target.value}:${minute}`)}>
              {HOURS.map((h) => (
                <option key={h} value={h}>
                  {digits.format(Number(h))}
                </option>
              ))}
            </Select>
            <span aria-hidden className="text-muted">
              :
            </span>
            <Select aria-label={t("minute")} value={minute} onChange={(e) => onChange(`${day}T${hour}:${e.target.value}`)}>
              {MINUTES.map((m) => (
                <option key={m} value={m}>
                  {digits.format(Number(m))}
                </option>
              ))}
            </Select>
          </div>
          <Button variant="ghost" size="sm" onClick={() => onChange("")} icon={<X className="size-4" aria-hidden />}>
            {t("clear")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
