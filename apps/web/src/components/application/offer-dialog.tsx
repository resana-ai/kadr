"use client";

import { Button } from "@resana/ui/button";
import { DatePicker } from "@resana/ui/date-picker";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Refine } from "@/components/refine";
import { useRouter } from "@/i18n/navigation";
import { PayCheck } from "@/components/offers/pay-check";
import { PayNote } from "@/components/pay-note";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import { readToman } from "@/lib/toman";

export function OfferDialog({
  applicationId,
  displayName,
  open,
  onClose,
}: {
  applicationId: string;
  displayName: string;
  open: boolean;
  onClose: () => void;
}) {
  const t = useTranslations("offerDialog");
  const locale = useLocale() as "en" | "fa";
  const common = useTranslations("common");
  const toast = useToast();
  const router = useRouter();
  const [salary, setSalary] = useState("");
  const [start, setStart] = useState<string | null>(null);
  const [benefits, setBenefits] = useState("");
  const [busy, setBusy] = useState(false);

  const amount = readToman(salary) * 10;

  async function submit() {
    if (!start || !amount) return;
    setBusy(true);
    try {
      const offer = await api<{ id: string }>(`/v1/applications/${applicationId}/offers`, {
        body: {
          salary: { amount, currency: "IRR" },
          start_date: start,
          benefits: benefits || null,
        },
      });
      router.push(`/offers/${offer.id}`);
    } catch (error) {
      const e = error instanceof ApiError ? error : null;
      toast.push({ tone: "error", title: common("errorTitle"), description: e?.message });
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={t("title", { name: displayName })}
      description={t("description")}
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}><X aria-hidden />
            {common("cancel")}
          </Button>
          <Button variant="primary" onClick={submit} loading={busy} disabled={!start || !amount}>
            {t("submit")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <Field label={t("salary")} hint={t("salaryHint")} required>
          {(p) => <Input {...p} inputMode="numeric" dir="ltr" value={salary} onChange={(e) => setSalary(e.target.value)} />}
        </Field>
        <PayNote exact={salary} />
        {open ? <PayCheck applicationId={applicationId} amount={amount} /> : null}
        <Field label={t("start")} required>
          {(p) => <DatePicker locale={locale} id={p.id} value={start} onChange={setStart} label={t("start")} />}
        </Field>
        <Field label={t("benefits")}>{(p) => <Textarea {...p} value={benefits} onChange={(e) => setBenefits(e.target.value)} rows={3} />}</Field>
        <Refine
          surface="offer_benefits"
          field="Benefits in a job offer"
          actions={["clearer", "shorten", "formal", "fix"]}
          value={benefits}
          onChange={setBenefits}
        />
      </div>
    </Dialog>
  );
}
