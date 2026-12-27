import { fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ComparePicker, type Pick } from "@/components/review/compare-picker";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const push = vi.fn();
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push }) }));

function people(count: number): Pick[] {
  return Array.from({ length: count }, (_, i) => ({
    id: `app_${i + 1}`,
    display_name: `Person ${i + 1}`,
    band: i === 0 ? "A" : null,
    stage_id: "stg_1",
    headline: i === 2 ? "Data engineer" : null,
  }));
}

function show(picks: Pick[], props: { initial?: string[]; compact?: boolean; locale?: "en" | "fa" } = {}) {
  const locale = props.locale ?? "en";
  return render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en}>
      <ComparePicker jobId="job_1" picks={picks} initial={props.initial ?? []} max={4} compact={props.compact} />
    </NextIntlClientProvider>,
  );
}

describe("ComparePicker", () => {
  afterEach(() => {
    push.mockReset();
  });

  it("needs two people before it compares and keeps the order they were chosen in", () => {
    show(people(5));
    const go = screen.getByRole("button", { name: "Compare" });
    expect(go).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /Person 3/ }));
    expect(go).toBeDisabled();
    expect(screen.getByText("1 of 4 chosen")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: /Person 1/ }));
    expect(go).toBeEnabled();
    fireEvent.click(go);
    expect(push).toHaveBeenCalledWith("/jobs/job_1/compare?ids=app_3,app_1");
  });

  it("stops at four and lets one go again", () => {
    show(people(6));
    for (const n of [1, 2, 3, 4]) fireEvent.click(screen.getByRole("checkbox", { name: new RegExp(`Person ${n}`) }));
    expect(screen.getByText("4 of 4 chosen")).toBeInTheDocument();
    const fifth = screen.getByRole("checkbox", { name: /Person 5/ });
    expect(fifth).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /Person 2/ }));
    expect(fifth).toBeEnabled();
    fireEvent.click(fifth);
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));
    expect(push).toHaveBeenCalledWith("/jobs/job_1/compare?ids=app_1,app_3,app_4,app_5");
  });

  it("searches names and headlines once the list is long", () => {
    show(people(4));
    expect(screen.queryByRole("searchbox")).toBeNull();
    document.body.innerHTML = "";
    show(people(12));
    const search = screen.getByRole("searchbox", { name: "Search by name or headline" });
    fireEvent.change(search, { target: { value: "data eng" } });
    expect(screen.getAllByRole("checkbox")).toHaveLength(1);
    expect(screen.getByRole("checkbox", { name: /Person 3/ })).toBeInTheDocument();
    fireEvent.change(search, { target: { value: "nobody" } });
    expect(screen.queryAllByRole("checkbox")).toHaveLength(0);
    expect(screen.getByText("Nobody matches that search.")).toBeInTheDocument();
  });

  it("starts from the current selection, drops people who left the job, and opens on demand", () => {
    show(people(5), { initial: ["app_2", "app_gone", "app_4"], compact: true });
    expect(screen.queryByRole("checkbox")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Change selection" }));
    const region = screen.getByRole("region", { name: "Choose candidates" });
    expect(within(region).getByText("2 of 4 chosen")).toBeInTheDocument();
    expect(within(region).getByRole("checkbox", { name: /Person 2/ })).toBeChecked();
    expect(within(region).getByRole("checkbox", { name: /Person 1/ })).not.toBeChecked();
  });

  it("speaks Persian with Persian digits", () => {
    show(people(3), { locale: "fa" });
    expect(screen.getByText("۰ از ۴ انتخاب شده")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "مقایسه" })).toBeDisabled();
  });
});
