import type { Card } from "@/lib/types";

export type Label = readonly [string, string];

export interface WorkItem {
  id: string;
  title: string;
  detail: Label;
  action: Label;
  href: string;
  urgent: boolean;
  sort: number;
}

export function summary(items: WorkItem[], fa: boolean): string {
  const counts = new Map<string, number>();
  for (const item of items) {
    const action = item.action[fa ? 1 : 0];
    counts.set(action, (counts.get(action) ?? 0) + 1);
  }
  return Array.from(
    counts,
    ([label, count]) => label + " · " + count.toLocaleString(fa ? "fa" : "en"),
  ).join("\n");
}

export function prioritize(items: WorkItem[]) {
  return [...items].sort((a, b) => Number(b.urgent) - Number(a.urgent) || a.sort - b.sort);
}

type Applicant = Pick<
  Card,
  | "id"
  | "display_name"
  | "job_id"
  | "job_title"
  | "status"
  | "days_in_stage"
  | "needs_review"
  | "sla_breached"
  | "owner_id"
  | "source"
>;

export function applicationPlan(cards: Applicant[]): WorkItem[] {
  return cards
    .filter((card) => card.status === "active")
    .map((card) => {
      const days = Math.max(card.days_in_stage, 0);
      const urgent = card.sla_breached || card.needs_review || days >= 7;
      const action: Label = card.sla_breached
        ? ["Review missed deadline", "بررسی دیرکرد"]
        : card.needs_review
          ? ["Review flags", "بررسی موارد علامت‌دار"]
          : days >= 7
            ? ["Follow up", "پیگیری پرونده"]
            : card.source.type === "transfer"
              ? ["Review referral", "بررسی معرفی"]
              : !card.owner_id
                ? ["Check assignment", "تعیین مسئول"]
                : ["Review stage", "بررسی مرحله"];
      return {
        id: card.id,
        title: card.display_name,
        href:
          "/jobs/" +
          encodeURIComponent(card.job_id) +
          "/pipeline?app=" +
          encodeURIComponent(card.id),
        urgent,
        sort: -days,
        detail: [
          [card.job_title, days + (days === 1 ? " day in stage" : " days in stage")]
            .filter(Boolean)
            .join(" · "),
          [card.job_title, days.toLocaleString("fa") + " روز در مرحله فعلی"]
            .filter(Boolean)
            .join(" · "),
        ],
        action,
      };
    });
}
