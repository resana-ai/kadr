import { BookOpen } from "lucide-react";
import { setRequestLocale } from "next-intl/server";
import { ThemeToggle } from "@/components/shell/theme-toggle";
import GuideArt from "@/components/guide-art";
import { ProductGuide } from "@/components/product-guide";
import styles from "@/components/hiring-scene.module.css";

const content = {
  en: [
    "Kadr guide",
    "You need a Resana account and permission to manage the job in your organization. A team can use Kadr on its own.",
    [
      "Create a job",
      "Choose New job, enter a title and work location, then save a draft. In Jobs, switch to Drafts to find it again. Choose who will review it before publishing.",
      "/jobs/new",
    ],
    [
      "Review applications",
      "From Jobs, open the position. Add the applicant and their contact details or open a submitted application. Read the résumé before using any screening suggestion.",
      "/jobs",
    ],
    [
      "Plan interviews",
      "Open Interviews to check upcoming meetings. Record independent feedback on the candidate before comparing notes with the team.",
      "/interviews",
    ],
    [
      "Review an offer",
      "Find the candidate in Offers. Confirm the terms, obtain any required approval and review the recipient before sending. An agent cannot make the final decision.",
      "/offers",
    ],
  ],
  fa: [
    "راهنمای کادر",
    "یک حساب رسانا و اجازه‌ی ساختن آگهی در شرکتتان لازم دارید. به محصول دیگری نیاز نیست.",
    [
      "ساخت آگهی",
      "«آگهی جدید» را بزنید و عنوان و محل کار را وارد کنید. پیش‌نویس در بخش آگهی‌ها می‌آید. قبل از انتشار، تیم استخدام را انتخاب کنید.",
      "/jobs/new",
    ],
    [
      "بررسی درخواست‌ها",
      "از بخش آگهی‌ها یکی را باز کنید. می‌توانید خودتان کاندید اضافه کنید یا درخواست‌های رسیده را بخوانید. قبل از قبول کردن نظر هوش مصنوعی، خودتان رزومه را ببینید.",
      "/jobs",
    ],
    [
      "برنامه‌ریزی مصاحبه",
      "مصاحبه‌های پیش رو در بخش «مصاحبه‌ها» است. اول نظر خودتان را ثبت کنید، بعد نظر بقیه‌ی تیم را ببینید.",
      "/interviews",
    ],
    [
      "بررسی پیشنهاد همکاری",
      "کاندید را در بخش «پیشنهادها» پیدا کنید. شرایط و گیرنده را ببینید و قبل از ارسال تأییدهای لازم را بگیرید. تصمیم آخر با تیم است.",
      "/offers",
    ],
  ],
} as const;

export default async function Guide({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const fa = locale === "fa";
  const prefix = fa ? "/fa" : "";
  const [title, intro, ...sections] = fa ? content.fa : content.en;
  return (
    <main id="main" className={styles.page}>
      <div className={styles.wrap}>
        <header className={styles.nav}>
          <a href={prefix + "/signin"} className={styles.brand}>
            <BookOpen aria-hidden />
            Kadr
          </a>
          <ThemeToggle />
        </header>
        <ProductGuide title={title} intro={intro} sections={sections} fa={fa} prefix={prefix} />
        <GuideArt locale={fa ? "fa" : "en"} />
      </div>
    </main>
  );
}
