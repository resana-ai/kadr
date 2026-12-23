"use client";

import { buttonClass } from "@resana/ui/button";
import { ResanaMark } from "@resana/ui/product-icon";
import { localizedReturnTo } from "@/lib/return-to";
import { Languages } from "lucide-react";
import { useSearchParams } from "next/navigation";

export function SignInButton({ label, locale }: { label: string; locale: string }) {
  const params = useSearchParams();
  const returnTo = localizedReturnTo(params.get("returnTo"), locale === "fa" ? "fa" : "en");
  const href = `/api/auth/login?returnTo=${encodeURIComponent(returnTo)}`;
  return (
    <a href={href} className={buttonClass({ variant: "primary", size: "lg", className: "mt-8 w-full" })}>
      <ResanaMark className="h-6 w-5 brightness-0 invert" />
      {label}
    </a>
  );
}

export function SignInLocale({ locale }: { locale: string }) {
  const params = useSearchParams();
  const other = locale === "fa" ? "en" : "fa";
  const target = localizedReturnTo(params.get("returnTo"), other);
  const href = "/" + other + "/signin?" + new URLSearchParams({ returnTo: target });
  return (
    <a href={href} lang={other} hrefLang={other} className="inline-flex min-h-11 min-w-11 items-center justify-center gap-1.5"
      aria-label={other === "fa" ? "فارسی" : "English"}>
      <Languages size={17} aria-hidden />
      <span dir="ltr">{other === "fa" ? "FA" : "EN"}</span>
    </a>
  );
}
