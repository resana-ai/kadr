"use client";

import { Coins, TriangleAlert } from "lucide-react";
import { useLocale } from "next-intl";
import { payProblem, type PayPeriod, readToman, tomanWords } from "@/lib/toman";

const PROBLEM = {
  order: { fa: "حداقل از حداکثر بیشتر است.", en: "The minimum is more than the maximum." },
  low: { fa: "این مبلغ خیلی کم است. مبلغ را کامل و به تومان بنویسید؛ مثلاً ۲۵ میلیون تومان یعنی ۲۵۰۰۰۰۰۰.", en: "This is very low. Write the full amount in toman: 25 million toman is 25000000." },
  high: { fa: "این مبلغ خیلی زیاد است. شاید به ریال نوشته شده باشد. اگر درست است، ادامه دهید.", en: "This is very high. It may be in rials. If it is right, carry on." },
} as const;

export function PayNote({ low = "", high = "", exact, period = "month" }: { low?: string; high?: string; exact?: string; period?: Exclude<PayPeriod, "none"> }) {
  const locale = useLocale() === "fa" ? "fa" : "en";
  const from = readToman(exact ?? low);
  const to = readToman(exact ?? high);
  if (!from && !to) return null;
  const problem = payProblem(from, to, period);
  return (
    <div aria-live="polite" className="flex flex-col gap-1 text-sm">
      <p className="flex items-center gap-2 text-muted">
        <Coins className="size-4 shrink-0" strokeWidth={1.75} aria-hidden />
        {tomanWords(from, to, locale, period)}
      </p>
      {problem ? (
        <p className="flex items-start gap-2 font-medium">
          <TriangleAlert className="mt-0.5 size-4 shrink-0" strokeWidth={1.75} aria-hidden />
          {PROBLEM[problem][locale]}
        </p>
      ) : null}
    </div>
  );
}
