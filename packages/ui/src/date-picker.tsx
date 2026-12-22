"use client";

import { CalendarDays, ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { cn } from "./cn";
import { controlClass } from "./input";
import { formatNumber, JALALI_MONTHS, jalaliMonthLength, jalaliToGregorian, type Locale, toJalali, WEEKDAYS_FA } from "./jalali";

const WEEKDAYS_EN = ["Sa", "Su", "Mo", "Tu", "We", "Th", "Fr"];
const MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

const TEXT: Record<Locale, { pick: string; previous: string; next: string }> = {
  en: { pick: "Pick a date", previous: "Previous month", next: "Next month" },
  fa: { pick: "انتخاب تاریخ", previous: "ماه قبل", next: "ماه بعد" },
};

interface MonthView {
  year: number;
  month: number;
}

interface Cell {
  day: number;
  iso: string;
}

function iso(gy: number, gm: number, gd: number): string {
  return `${gy}-${String(gm).padStart(2, "0")}-${String(gd).padStart(2, "0")}`;
}

function fromIso(value: string): Date {
  return new Date(`${value}T12:00:00Z`);
}

function saturdayOffset(gy: number, gm: number, gd: number): number {
  return (new Date(Date.UTC(gy, gm - 1, gd)).getUTCDay() + 1) % 7;
}

function viewOf(date: Date, locale: Locale): MonthView {
  if (locale === "fa") {
    const j = toJalali(date);
    return { year: j.jy, month: j.jm };
  }
  return { year: date.getUTCFullYear(), month: date.getUTCMonth() + 1 };
}

function cellsOf(view: MonthView, locale: Locale): (Cell | null)[] {
  const cells: (Cell | null)[] = [];
  if (locale === "fa") {
    const first = jalaliToGregorian(view.year, view.month, 1);
    cells.push(...Array.from({ length: saturdayOffset(first.gy, first.gm, first.gd) }, () => null));
    for (let day = 1; day <= jalaliMonthLength(view.year, view.month); day += 1) {
      const g = jalaliToGregorian(view.year, view.month, day);
      cells.push({ day, iso: iso(g.gy, g.gm, g.gd) });
    }
    return cells;
  }
  cells.push(...Array.from({ length: saturdayOffset(view.year, view.month, 1) }, () => null));
  const length = new Date(Date.UTC(view.year, view.month, 0)).getUTCDate();
  for (let day = 1; day <= length; day += 1) cells.push({ day, iso: iso(view.year, view.month, day) });
  return cells;
}

function monthTitle(view: MonthView, locale: Locale): string {
  return locale === "fa"
    ? `${JALALI_MONTHS[view.month - 1]} ${formatNumber(view.year, "fa", { useGrouping: false })}`
    : `${MONTHS_EN[view.month - 1]} ${view.year}`;
}

function displayOf(value: string, locale: Locale): string {
  const date = fromIso(value);
  if (locale === "fa") {
    const j = toJalali(date);
    return `${formatNumber(j.jd, "fa")} ${JALALI_MONTHS[j.jm - 1]} ${formatNumber(j.jy, "fa", { useGrouping: false })}`;
  }
  return `${date.getUTCDate()} ${MONTHS_EN[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
}

export function DatePicker({
  value,
  onChange,
  id,
  min,
  locale = "en",
  label,
  placeholder,
}: {
  value: string | null;
  onChange: (value: string) => void;
  id?: string;
  min?: string;
  locale?: Locale;
  label?: string;
  placeholder?: string;
}) {
  const text = TEXT[locale];
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<MonthView>(() => viewOf(value ? fromIso(value) : new Date(), locale));
  const wrapper = useRef<HTMLDivElement>(null);
  const gridId = useId();

  useEffect(() => {
    if (!open) return;
    function onDown(event: MouseEvent) {
      if (!wrapper.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  const cells = useMemo(() => cellsOf(view, locale), [view, locale]);
  const display = value ? displayOf(value, locale) : "";
  const weekdays = locale === "fa" ? WEEKDAYS_FA : WEEKDAYS_EN;

  function shift(delta: number) {
    setView((v) => {
      const m = v.month + delta;
      if (m < 1) return { year: v.year - 1, month: 12 };
      if (m > 12) return { year: v.year + 1, month: 1 };
      return { year: v.year, month: m };
    });
  }

  return (
    <div ref={wrapper} className="relative">
      <button
        id={id}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={label ?? text.pick}
        onClick={() => setOpen((o) => !o)}
        className={cn(controlClass, "flex h-10 items-center justify-between gap-2 text-start")}
      >
        <span className={display ? "" : "text-muted"}>{display || placeholder || text.pick}</span>
        <CalendarDays className="size-4 text-muted" strokeWidth={1.75} aria-hidden />
      </button>
      {open ? (
        <div role="dialog" aria-label={label ?? text.pick} className="absolute z-50 mt-2 w-72 animate-pop rounded-xl border border-line bg-surface p-3 shadow-xl">
          <div className="mb-2 flex items-center justify-between">
            <button type="button" onClick={() => shift(-1)} className="grid size-8 place-items-center rounded-lg hover:bg-fg/5" aria-label={text.previous}>
              <ChevronRight className="size-4 ltr:rotate-180" strokeWidth={1.75} aria-hidden />
            </button>
            <span className="text-sm font-bold">{monthTitle(view, locale)}</span>
            <button type="button" onClick={() => shift(1)} className="grid size-8 place-items-center rounded-lg hover:bg-fg/5" aria-label={text.next}>
              <ChevronLeft className="size-4 ltr:rotate-180" strokeWidth={1.75} aria-hidden />
            </button>
          </div>
          <div id={gridId} role="grid" className="grid grid-cols-7 gap-1 text-center text-xs">
            {weekdays.map((d) => (
              <span key={d} role="columnheader" className="py-1 font-medium text-muted">
                {d}
              </span>
            ))}
            {cells.map((cell, index) =>
              cell ? (
                <button
                  key={cell.iso}
                  type="button"
                  role="gridcell"
                  aria-selected={value === cell.iso}
                  disabled={Boolean(min && cell.iso < min)}
                  onClick={() => {
                    onChange(cell.iso);
                    setOpen(false);
                  }}
                  className={cn(
                    "grid h-8 place-items-center rounded-lg tabular-nums transition-colors disabled:opacity-30",
                    value === cell.iso ? "bg-flow font-semibold text-white" : "hover:bg-fg/5",
                    index % 7 === 6 && value !== cell.iso && "text-red-copper",
                  )}
                >
                  {formatNumber(cell.day, locale)}
                </button>
              ) : (
                <span key={`e${index}`} />
              ),
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
