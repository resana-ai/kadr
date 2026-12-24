"use client";

import { Button } from "@resana/ui/button";
import { useToast } from "@resana/ui/toast";
import { ShieldCheck } from "lucide-react";
import { useTranslations } from "next-intl";
import { type FormEvent, useId, useRef, useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function ContactReview({
  candidateId,
  version,
  kind,
  current,
  editable,
}: {
  candidateId: string;
  version: number;
  kind: "email" | "phone";
  current: string[];
  editable: boolean;
}) {
  const t = useTranslations("candidates.review");
  const input = useId();
  const router = useRouter();
  const toast = useToast();
  const pending = useRef(false);
  const valueInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<"stale" | "conflict" | "invalid" | "failed" | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editable || pending.current) return;
    const form = event.currentTarget;
    const value = valueInput.current?.value.trim();
    if (!value) {
      setError("invalid");
      return;
    }
    pending.current = true;
    setBusy(true);
    setError(null);
    try {
      await api(`/v1/candidates/${encodeURIComponent(candidateId)}`, {
        method: "PATCH",
        body: { review_contact: kind, review_version: version, [`add_${kind}`]: value },
      });
      form.reset();
      toast.push({ tone: "success", title: t("verified") });
      router.refresh();
    } catch (cause) {
      pending.current = false;
      setBusy(false);
      if (cause instanceof ApiError) {
        if (cause.code === "KADR_CONTACT_CONFLICT") return setError("conflict");
        if (cause.code === "KADR_CONTACT_REVIEW_STALE") return setError("stale");
        if (cause.status === 422) return setError("invalid");
      }
      setError("failed");
    }
  }

  return (
    <section className="min-w-0 space-y-2 rounded-xl border border-line bg-surface-2 p-3" aria-labelledby={`${input}-title`}>
      <h3 id={`${input}-title`} className="flex items-center gap-2 font-semibold">
        <ShieldCheck aria-hidden className="size-4 shrink-0" />
        {t(kind)}
      </h3>
      {current.map((value) => <bdi dir="ltr" key={value} className="block [overflow-wrap:anywhere]">{value}</bdi>)}
      <p id={`${input}-hint`} className="text-xs leading-relaxed text-muted">{t(editable ? "blocked" : "ask")}</p>
      {editable ? (
        <form onSubmit={submit} className="grid min-w-0 gap-2">
          <label htmlFor={input} className="font-medium">{t(kind === "email" ? "checkEmail" : "checkPhone")}</label>
          <input
            id={input}
            dir="ltr"
            ref={valueInput}
            type={kind === "email" ? "email" : "tel"}
            autoComplete="off"
            spellCheck={false}
            required
            disabled={busy}
            aria-invalid={error === "invalid"}
            aria-describedby={`${input}-hint`}
            className="min-h-11 w-full min-w-0 rounded-control border border-line bg-surface px-3"
          />
          {error ? <p role="alert" className="text-sm">{t(error)}</p> : null}
          {error === "stale" ? (
            <Button type="button" onClick={() => router.refresh()}>{t("reload")}</Button>
          ) : (
            <Button type="submit" disabled={busy} loading={busy}>{t("confirm")}</Button>
          )}
        </form>
      ) : null}
    </section>
  );
}

