export const options = {
  stage_category: [
    ["applied", "Applied", "درخواست"],
    ["screen", "Screening", "غربالگری"],
    ["assessment", "Assessment", "ارزیابی"],
    ["interview", "Interview", "مصاحبه"],
    ["offer", "Offer", "پیشنهاد"],
    ["hired", "Hired", "استخدام"],
    ["rejected", "Rejected", "ردشده"],
  ],
  status: [
    ["active", "Active", "فعال"],
    ["rejection_scheduled", "Pending rejection", "پیام رد هنوز ارسال نشده"],
    ["hired", "Hired", "استخدام‌شده"],
    ["rejected", "Rejected", "ردشده"],
    ["withdrawn", "Withdrawn", "انصراف"],
  ],
  band: [
    ["A", "A", "A"],
    ["B", "B", "B"],
    ["C", "C", "C"],
    ["insufficient", "Not enough information", "اطلاعات کافی نیست"],
  ],
} as const;

export const keys = ["stage_category", "status", "band"] as const;
export type InboxFilters = Partial<
  Record<(typeof keys)[number] | "tag" | "view" | "q" | "cursor", string>
>;

export function refine(filters: InboxFilters) {
  const out = new URLSearchParams();
  for (const key of keys) {
    const value = filters[key];
    if (value && options[key].some(([id]) => id === value)) out.set(key, value);
  }
  const tag =
    typeof filters.tag === "string" ? filters.tag.trim().slice(0, 60) : "";
  if (tag) out.set("tag", tag);
  return out;
}

export const inboxPageSize = 20;

export function inboxOffset(value: unknown) {
  if (typeof value !== "string" || !/^[1-9][0-9]{0,8}$/.test(value)) return 0;
  return Number(value);
}
