import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it } from "vitest";
import { WorkHistory } from "@/components/candidates/work-history";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const first = { company: "North Works", title: "Analyst", from: "۱۳۹۳", to: "۱۳۹۵" };
const next = { company: "گروه صنعت", title: "مدیر تولید", from: "۱۴۰۲", to: "اکنون" };

describe("work history", () => {
  it.each(["fa", "en"] as const)("identifies extracted fields as pending a check in %s", (locale) => {
    const messages = locale === "fa" ? fa : en;
    const text = messages.candidates;
    render(
      <NextIntlClientProvider locale={locale} messages={messages}>
        <WorkHistory entries={[first, next]} source={{ source: "parsed", confidence: 0.8 }} hasApplication />
      </NextIntlClientProvider>,
    );
    expect(screen.getByRole("region", { name: text.history.title })).toHaveTextContent(text.history.verify);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByText(first.title)).toBeVisible();
    expect(screen.getByText(next.company)).toBeVisible();
    expect(screen.getByText(locale === "fa" ? "1393 تا 1395" : "1393 to 1395")).toBeVisible();
    expect(screen.getByText(new RegExp(text.history.current))).toBeVisible();
    expect(screen.getByRole("link", { name: text.review.original })).toHaveAttribute("href", "#applications");
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("omits unknown shapes, contact fragments, reversed dates and unsupported calendars", () => {
    const entries = [
      null, "raw", { ...first, company: ["Unexpected"] }, { ...first, title: "user@example.org" },
      { ...first, company: "Home 123456789" }, { ...first, to: "۱۳۹۰" }, { ...first, to: "2028" },
      { ...first, title: "Wrong\u202eSide" }, { ...first, privateField: "hidden" },
    ];
    const { container } = render(
      <NextIntlClientProvider locale="en" messages={en}>
        <WorkHistory entries={entries} hasApplication={false} />
      </NextIntlClientProvider>,
    );
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.getByText(en.candidates.history.partial)).toBeVisible();
    expect(screen.getByText(en.candidates.history.verify)).toBeVisible();
    expect(container).not.toHaveTextContent(/raw|Unexpected|user@|123456|Wrong|hidden/);
    expect(screen.queryByRole("link")).toBeNull();
  });

  it("does not infer any history from authorization-filtered data", () => {
    const { container } = render(
      <NextIntlClientProvider locale="en" messages={en}>
        <WorkHistory entries={undefined} hasApplication />
        <WorkHistory entries={[]} hasApplication />
      </NextIntlClientProvider>,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it("shows an incomplete notice when the extracted list exceeds the parser limit", () => {
    render(
      <NextIntlClientProvider locale="en" messages={en}>
        <WorkHistory entries={Array(13).fill(first)} source={{ source: "manual" }} hasApplication />
      </NextIntlClientProvider>,
    );
    expect(screen.getAllByRole("listitem")).toHaveLength(12);
    expect(screen.getByText(en.candidates.history.partial)).toBeVisible();
    expect(screen.queryByText(en.candidates.history.verify)).toBeNull();
  });
});
