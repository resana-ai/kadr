import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it, vi } from "vitest";
import { ResumeReview } from "@/components/candidates/resume-review";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const uncertain = { low_confidence: true, source: "ocr", value: "private text" };
const evidence = { name: uncertain, email: uncertain, phone: uncertain, "profile.experience": uncertain };

describe("résumé review guidance", () => {
  it.each(["fa", "en"] as const)("shows only visible uncertain fields, with an explicit action in %s", (locale) => {
    const messages = locale === "fa" ? fa : en;
    const copy = messages.candidates.review;
    const onReview = vi.fn();
    render(
      <NextIntlClientProvider locale={locale} messages={messages}>
        <ResumeReview sources={evidence} anonymous={false} emailVisible phoneVisible={false} onReview={onReview} />
      </NextIntlClientProvider>,
    );
    expect(screen.getByRole("complementary", { name: copy.title })).toBeInTheDocument();
    for (const text of [copy.name, copy.email, copy.experience, copy.hint]) {
      expect(screen.getByText(text)).toBeInTheDocument();
    }
    expect(screen.queryByText(copy.phone)).toBeNull();
    expect(screen.queryByText(/private text/)).toBeNull();
    expect(onReview).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: copy.open }));
    expect(onReview).toHaveBeenCalledOnce();
  });

  it("does not flag hidden contacts, anonymous identities, manual data or unrelated fields", () => {
    const { container } = render(
      <NextIntlClientProvider locale="en" messages={en}>
        <ResumeReview sources={evidence} anonymous emailVisible phoneVisible />
        <ResumeReview sources={{ email: uncertain, phone: uncertain }} anonymous={false} emailVisible={false} phoneVisible={false} />
        <ResumeReview sources={{ name: { source: "manual" }, city: uncertain }} anonymous={false} emailVisible phoneVisible />
      </NextIntlClientProvider>,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
