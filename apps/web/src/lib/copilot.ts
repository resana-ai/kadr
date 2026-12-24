import { copilotEndpoint } from "./copilot-launcher";
export type CopilotLang = "fa" | "en";

export const COPILOT_SUGGESTIONS: Record<CopilotLang, string[]> = {
  en: [
    "How is our hiring pipeline doing this week?",
    "Who applied this week, and who is waiting for a decision?",
    "Open a senior backend developer role in Tehran and publish it on our careers site",
  ],
  fa: [
    "وضعیت فرایند استخدام این هفته چطور است؟",
    "این هفته چه کسانی درخواست داده‌اند و چه کسانی منتظر تصمیم‌اند؟",
    "یک آگهی برنامه‌نویس ارشد بک‌اند در تهران بساز و در سایت فرصت‌های شغلی منتشرش کن",
  ],
};

const BY_ROUTE: { match: RegExp; en: string[]; fa: string[] }[] = [
  {
    match: /^\/jobs\/[^/]+\/(pipeline|review|compare)/,
    en: [
      "Who in this pipeline should I interview first, and why?",
      "Summarise where every applicant on this job stands",
      "Draft kind rejections for the applicants in band C",
    ],
    fa: [
      "از بین کاندیدهای این آگهی اول با چه کسی مصاحبه کنم و چرا؟",
      "وضعیت همه‌ی کاندیدهای این آگهی را خلاصه کن",
      "برای کاندیدهایی که معیارها را ندارند پیام رد محترمانه بنویس",
    ],
  },
  {
    match: /^\/jobs/,
    en: [
      "Which of our open jobs needs attention this week?",
      "Write a job post for a senior product designer in Tehran",
      "Which jobs have had no new applicants for two weeks?",
    ],
    fa: [
      "این هفته کدام آگهی باز به رسیدگی نیاز دارد؟",
      "یک آگهی برای طراح ارشد محصول در تهران بنویس",
      "کدام آگهی‌ها دو هفته است کاندید جدید نداشته‌اند؟",
    ],
  },
  {
    match: /^\/candidates/,
    en: [
      "Find past applicants who fit our open backend roles",
      "Who have we interviewed but not decided on yet?",
      "Which candidates have been waiting longest for an answer?",
    ],
    fa: [
      "کاندیدهای قبلی مناسب برای آگهی‌های باز بک‌اند را پیدا کن",
      "با چه کسانی مصاحبه کرده‌ایم ولی هنوز تصمیم نگرفته‌ایم؟",
      "کدام کاندیدها بیشتر از همه منتظر جواب مانده‌اند؟",
    ],
  },
  {
    match: /^\/interviews/,
    en: [
      "What interviews do I have this week, and what should I ask?",
      "Which interviews are still waiting for a scorecard?",
      "Suggest interview questions for a senior backend engineer",
    ],
    fa: [
      "این هفته چه مصاحبه‌هایی دارم و چه بپرسم؟",
      "کدام مصاحبه‌ها هنوز کارت ارزیابی ندارند؟",
      "برای مهندس ارشد بک‌اند سؤال مصاحبه پیشنهاد بده",
    ],
  },
  {
    match: /^\/(offers|approvals)/,
    en: [
      "Which offers are waiting for approval, and since when?",
      "Draft an offer for our strongest backend candidate",
      "What is holding up the approvals in my queue?",
    ],
    fa: [
      "کدام پیشنهادها منتظر تأییدند و از چه زمانی؟",
      "برای بهترین کاندید بک‌اند یک پیشنهاد همکاری بنویس",
      "تأییدهای من منتظر چه چیزی هستند؟",
    ],
  },
  {
    match: /^\/reports/,
    en: [
      "Where do applicants drop out of our funnel?",
      "Which source brought our best applicants this quarter?",
      "How long do we take to hire, and what slows us down?",
    ],
    fa: [
      "کاندیدها بیشتر در کدام مرحله از دست می‌روند؟",
      "این فصل بهترین کاندیدها از کجا آمدند؟",
      "استخدام ما چقدر طول می‌کشد و کجا معطل می‌شود؟",
    ],
  },
  {
    match: /^\/careers-builder/,
    en: [
      "Rewrite our careers page introduction to sound warmer",
      "Suggest three benefits worth putting first",
      "Which questions should our careers FAQ answer?",
    ],
    fa: [
      "متن معرفی سایت فرصت‌های شغلی را صمیمی‌تر بنویس",
      "سه مزیت پیشنهاد بده که اول بیاوریم",
      "در سؤال‌های رایج سایت فرصت‌های شغلی چه بنویسیم؟",
    ],
  },
];

export function suggestionsFor(pathname: string, lang: CopilotLang): string[] {
  const route = BY_ROUTE.find((entry) => entry.match.test(pathname));
  return route ? route[lang] : COPILOT_SUGGESTIONS[lang];
}

export function copilotUrl(): string | null {
  const base = process.env.RESANA_COPILOT_URL;
  return copilotEndpoint(base) ?? null;
}
