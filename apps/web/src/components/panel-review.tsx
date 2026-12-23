"use client";

import { ArrowUpRight, Sparkles } from "lucide-react";
import { useLocale } from "next-intl";
import { createContext, useContext, type ReactNode } from "react";
import { launchUrl, menuLinks } from "@/lib/copilot-launcher";
import styles from "./hiring-scene.module.css";

const labels = {
  kadr_roles: ["Review this public role", "بررسی این آگهی عمومی"],
  interview_kit: ["Check interviews and assessment kits", "بررسی مصاحبه‌ها و آزمون‌ها"],
  offer_checks: ["Check salary and verification options", "بررسی حقوق و گزینه‌های استعلام"],
  channel_review: ["Compare hiring channels", "مقایسهٔ کانال‌های جذب"],
  pipeline_insights: ["Review organization activity · 30 days", "بررسی فعالیت ۳۰ روز اخیر سازمان"],
} as const;

export type ReviewKey = keyof typeof labels;
const Workspace = createContext<string | null>(null);

export function ReviewScope({ href, children }: { href: string | null; children: ReactNode }) {
  return <Workspace.Provider value={href}>{children}</Workspace.Provider>;
}

export function PanelReview({
  review,
  subject,
}: {
  review: ReviewKey;
  subject?: string | undefined;
}) {
  const fa = useLocale() === "fa";
  const lang = fa ? "fa" : "en";
  const link = menuLinks(useContext(Workspace), lang)[0];
  if (!link) return null;
  const url = new URL(link.href);
  const org = url.searchParams.get("org");
  if (!org) return null;
  url.search = "";
  let href: string | null;
  if (review === "kadr_roles") {
    href = launchUrl(url.href, org, subject ?? "", lang, "kadr_roles");
  } else if (review === "pipeline_insights") {
    href = link.href;
  } else {
    url.search = new URLSearchParams({ org, lang, playbook: review }).toString();
    href = url.href;
  }
  if (!href) return null;
  if (review !== "pipeline_insights") {
    const destination = new URL(href);
    destination.searchParams.set(
      "guidance",
      review === "kadr_roles" ? "actions" : review === "offer_checks" ? "risks" : "actions",
    );
    href = destination.href;
  }
  return (
    <a
      className={styles.review}
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      referrerPolicy="no-referrer"
    >
      <Sparkles size={16} strokeWidth={1.6} aria-hidden />
      <span>{fa ? "پیش‌نمایش در دستیار هوشمند" : "AI preview in Copilot"}</span>
      <span>{labels[review][fa ? 1 : 0]}</span>
      <ArrowUpRight size={15} strokeWidth={1.6} aria-hidden />
    </a>
  );
}
