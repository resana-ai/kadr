"use client";

import { useSearchParams } from "next/navigation";

export function SignInNotice({ text }: { text: string }) {
  if (!useSearchParams().get("error")) return null;
  return (
    <p role="alert" className="mx-auto mt-4 w-fit max-w-[90vw] rounded-xl bg-red-copper/10 px-4 py-3 text-sm text-danger-700 dark:text-red-copper">
      {text}
    </p>
  );
}
