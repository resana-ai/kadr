import { ToastProvider } from "@resana/ui/toast";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NewJobForm } from "@/components/jobs/new-job-form";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({
  useRouter: () => ({ push }),
  Link: (props: ComponentProps<"a">) => <a {...props} />,
}));

const messages = { en, fa };
const fetcher = vi.fn<typeof fetch>();

function mount(locale: "en" | "fa" = "en") {
  vi.stubGlobal("fetch", fetcher);
  const copy = messages[locale];
  const wrapper = render(
    <NextIntlClientProvider locale={locale} messages={copy}>
      <ToastProvider>
        <NewJobForm templates={[]} />
      </ToastProvider>
    </NextIntlClientProvider>,
  );
  const t = copy.newJob;
  fireEvent.click(screen.getByText(t.sources.scratch.title));
  const title = screen.getByPlaceholderText(t.titlePlaceholder);
  fireEvent.change(title, { target: { value: "Research coordinator" } });
  return { t, title, wrapper };
}

function attempt(n: number) {
  const call = fetcher.mock.calls[n];
  if (!call) throw new Error("Missing job creation request");
  const [url, options] = call;
  expect(url).toBe("/api/kadr/v1/jobs");
  expect(options?.method).toBe("POST");
  const key = new Headers(options?.headers).get("Idempotency-Key");
  expect(key).toBeTruthy();
  return { key, body: options?.body };
}

afterEach(() => {
  vi.unstubAllGlobals();
  fetcher.mockReset();
  push.mockReset();
});

describe("New job recovery", () => {
  it.each(["en", "fa"] as const)("keeps one operation across uncertain saves, then retires it in %s", async (locale) => {
    const { t, wrapper } = mount(locale);
    fetcher
      .mockRejectedValueOnce(new TypeError("connection closed"))
      .mockResolvedValueOnce(Response.json({}, { status: 409 }))
      .mockResolvedValueOnce(Response.json({ id: "job_one" }, { status: 201, headers: { "Idempotent-Replayed": "true" } }))
      .mockResolvedValueOnce(Response.json({ id: "job_two" }, { status: 201 }));
    fireEvent.click(screen.getByText(t.submit));
    await screen.findByText(t.unconfirmed);
    const link = screen.getByRole("link", { name: t.reviewDrafts });
    expect(link).toHaveAttribute("href", "/jobs?status=draft");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noreferrer");
    expect(fetcher).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText(t.sameAttempt));
    await screen.findByText(t.unconfirmed);
    expect(attempt(1)).toEqual(attempt(0));
    fireEvent.click(screen.getByText(t.sameAttempt));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/jobs/job_one/edit?fresh=1"));
    expect(attempt(2)).toEqual(attempt(0));
    wrapper.unmount();
    mount(locale);
    fireEvent.click(screen.getByText(t.submit));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/jobs/job_two/edit?fresh=1"));
    expect(attempt(3).key).not.toEqual(attempt(0).key);
  });

  it("does not submit edits after an ambiguous save without explicit confirmation", async () => {
    const { t, title } = mount();
    fetcher
      .mockResolvedValueOnce(Response.json({}, { status: 502 }))
      .mockResolvedValueOnce(Response.json({ id: "job_edit" }, { status: 201 }));
    fireEvent.click(screen.getByText(t.submit));
    await screen.findByText(t.unconfirmed);
    fireEvent.change(title, { target: { value: "Changed job" } });
    expect(screen.getByText(t.changedAfterFailure)).toBeVisible();
    const submit = screen.getByRole("button", { name: t.submit });
    expect(submit).toBeDisabled();
    fireEvent.submit(submit.closest("form")!);
    expect(fetcher).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByText(t.acknowledgeChanges));
    expect(fetcher).toHaveBeenCalledTimes(1);
    fireEvent.click(submit);
    await waitFor(() => expect(push).toHaveBeenCalledTimes(1));
    expect(attempt(1).key).not.toEqual(attempt(0).key);
    expect(attempt(1).body).toContain("Changed job");
  });
});
