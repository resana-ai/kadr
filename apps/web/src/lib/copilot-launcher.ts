import type { JobListItem } from "@/lib/types";

export function publicRoles(
  jobs: Pick<JobListItem, "status" | "published_at" | "channels" | "title">[],
): string[] {
  return [
    ...new Set(
      jobs
        .filter(
          (job) =>
            job.status === "open" &&
            job.published_at &&
            job.channels.some((c) => c.channel === "careers" && c.status === "published"),
        )
        .map((job) => job.title.trim())
        .filter(safeTitle),
    ),
  ];
}

function safeTitle(value: string) {
  return (
    value.length <= 100 &&
    /^[\p{L}][\p{L}\p{M} +().#\-‌]*$/u.test(value) &&
    !/\p{L}\.\p{L}{2}/u.test(value)
  );
}

export function copilotEndpoint(base: string | undefined): string | undefined {
  if (!base) return undefined;
  let url: URL;
  try {
    url = new URL(base);
  } catch {
    return undefined;
  }
  if (url.username || url.password || url.search || url.hash || url.pathname !== "/copilot")
    return undefined;
  if (
    url.protocol !== "https:" &&
    !(url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname))
  )
    return undefined;
  return url.href;
}

export function launchUrl(
  base: string | undefined,
  org: string | null | undefined,
  value: string,
  lang: "en" | "fa",
  playbook: "channel_review" | "kadr_roles" = "channel_review",
): string | null {
  if (!base || !org || !/^org_[A-Za-z0-9]{10,48}$/.test(org) || !safeTitle(value)) return null;
  const endpoint = copilotEndpoint(base);
  if (!endpoint) return null;
  const url = new URL(endpoint);
  url.search = new URLSearchParams({ org, lang, playbook }).toString();
  url.hash = new URLSearchParams({ job: value }).toString();
  return url.href;
}

export function reviewLinks(
  base: string | undefined,
  org: string | null | undefined,
  lang: "en" | "fa",
  days = "30",
) {
  const endpoint = copilotEndpoint(base);
  if (!endpoint || !org || !/^org_[A-Za-z0-9]{10,48}$/.test(org)) return [];
  const period = ["7", "30", "90"].includes(days) ? days : "30";
  const fa = lang === "fa";
  return [
    {
      playbook: "pipeline_insights",
      label: fa ? "تحلیل جذب با هوش مصنوعی" : "AI hiring review",
      detail: fa
        ? "دستیار تعداد درخواست‌ها و مرحله‌های فعلی را بررسی می‌کند و یک اقدام بعدی پیشنهاد می‌دهد."
        : "Review recent submissions and their current stages. Ask AI to suggest one next step.",
    },
    {
      playbook: "pipeline_snapshot",
      label: fa ? "آمار و ابزارهای متصل" : "Hiring activity",
      detail: fa
        ? "تعداد درخواست‌ها و ابزارهای متصل به سازمان را بدون نیاز به مدل ببینید."
        : "See application counts and connected products without using an AI model.",
    },
    {
      playbook: "market_comparison",
      label: fa ? "مقایسهٔ بازار کار" : "Market comparison",
      detail: fa
        ? "عنوان عمومی شغل را در دستیار وارد کنید و آگهی‌ها و پروژه‌های مشابه را مقایسه کنید."
        : "Enter a public role in Copilot to compare job ads and freelance projects.",
    },
  ].map((item) => {
    const url = new URL(endpoint);
    url.search = new URLSearchParams({ org, lang, playbook: item.playbook }).toString();
    if (item.playbook !== "market_comparison") url.searchParams.set("days", period);
    return { ...item, href: url.href };
  });
}

export function menuLinks(href: string | null | undefined, lang: "en" | "fa") {
  if (!href) return [];
  let url: URL;
  try {
    url = new URL(href);
  } catch {
    return [];
  }
  const org = url.searchParams.get("org");
  url.search = "";
  url.hash = "";
  return reviewLinks(url.href, org, lang);
}
