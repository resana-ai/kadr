import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ToastProvider } from "@resana/ui/toast";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { NextSteps, type NextStep } from "@/components/next-steps";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const api = vi.fn();
vi.mock("@/lib/api/browser", () => ({ api: (...args: unknown[]) => api(...args) }));
vi.mock("@/i18n/navigation", () => ({ Link: ({ children, href }: { children: React.ReactNode; href: string }) => <a href={href}>{children}</a> }));

const base: NextStep = {
  key: "scorecard:int_1",
  kind: "scorecard",
  href: "/interviews/int_1/scorecard",
  job: { title: "کارشناس مالی", title_en: "Accountant" },
  person: "Mina Azadi",
  count: null,
  date: "2026-12-20T10:00:00Z",
  interview_id: null,
};

function show(items: NextStep[], locale: "en" | "fa" = "en") {
  api.mockResolvedValue({ items: [], more: 0 });
  return render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en}>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })}>
        <ToastProvider>
          <NextSteps initial={{ items, more: 0 }} />
        </ToastProvider>
      </QueryClientProvider>
    </NextIntlClientProvider>,
  );
}

describe("NextSteps", () => {
  beforeEach(() => api.mockReset());

  it("says why, in the reader's own language, and links to the page that does it", () => {
    show([base]);
    expect(screen.getByText("Write your scorecard for Mina Azadi")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Write the scorecard" })).toHaveAttribute("href", base.href);
  });

  it("has words for every kind in both languages", () => {
    expect(Object.keys(fa.nextSteps.kinds)).toEqual(Object.keys(en.nextSteps.kinds));
    for (const kind of Object.keys(en.nextSteps.kinds)) {
      const shown = show([{ ...base, kind, key: `${kind}:x_1`, count: 3 }], "fa");
      expect(shown.container.textContent).not.toContain("nextSteps.");
      shown.unmount();
    }
  });

  it("remembers what is not useful", async () => {
    show([base]);
    fireEvent.click(screen.getByRole("button", { name: "Not useful" }));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/v1/me/next-steps/hide", { body: { key: base.key } }));
    await waitFor(() => expect(screen.queryByText("Write your scorecard for Mina Azadi")).not.toBeInTheDocument());
  });

  it("asks before it writes to a candidate", async () => {
    show([{ ...base, kind: "invitation_unanswered", key: "invitation_unanswered:int_2", interview_id: "int_2" }]);
    fireEvent.click(screen.getByRole("button", { name: "Remind" }));
    expect(api).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Send the reminder"));
    await waitFor(() => expect(api).toHaveBeenCalledWith("/v1/interviews/int_2/remind", { method: "POST" }));
  });

  it("shows nothing when there is nothing to do", () => {
    const { container } = show([]);
    expect(container.querySelector("ul")).toBeNull();
  });
});
