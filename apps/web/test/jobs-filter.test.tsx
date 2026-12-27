import { fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { expect, test, vi } from "vitest";
import { JobsFilter } from "@/components/jobs/jobs-filter";
import en from "@/i18n/messages/en.json";

const replace = vi.fn();
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ replace }), usePathname: () => "/jobs" }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams("q=Orchid&status=all&cursor=last"),
}));
vi.mock("@/components/jobs/job-pins", () => ({ JobPins: () => null }));

test("uses a native group and applies the typed query and status together from a later page", () => {
  vi.useFakeTimers();
  try {
    render(
      <NextIntlClientProvider locale="en" messages={en}>
        <JobsFilter />
      </NextIntlClientProvider>,
    );
    const group = within(screen.getByRole("radiogroup", { name: "Job status" }));
    expect(group.getAllByRole("radio")).toHaveLength(5);
    expect(group.getByRole("radio", { name: "All", checked: true })).toBeInstanceOf(HTMLInputElement);
    fireEvent.change(screen.getByRole("textbox", { name: "Search job titles" }), { target: { value: "Design" } });
    fireEvent.click(group.getByRole("radio", { name: "Drafts" }));
    vi.runOnlyPendingTimers();
    expect(replace).toHaveBeenCalledTimes(1);
    expect(replace).toHaveBeenCalledWith("/jobs?q=Design&status=draft");
  } finally {
    vi.useRealTimers();
  }
});

