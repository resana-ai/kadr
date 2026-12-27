import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApplicationTimeline } from "@/components/application/application-timeline";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

function show(locale: "en" | "fa") {
  const client = new QueryClient();
  function panel(id: string, refresh = 0) {
    return (
      <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en} timeZone="Asia/Tehran">
        <QueryClientProvider client={client}>
          <ApplicationTimeline applicationId={id} refresh={refresh} />
        </QueryClientProvider>
      </NextIntlClientProvider>
    );
  }
  const view = render(panel("app_A"));
  return (id: string, refresh = 0) => view.rerender(panel(id, refresh));
}

const row = (id: number, kind = "application.moved") => ({
  id: `item_${id}`, at: "2026-12-14T17:46:00Z", kind, actor: { type: "service", id: "vaght" }, meta: {},
});
const page = (items: ReturnType<typeof row>[], next: string | null = null) =>
  Response.json({ items, next_cursor: next });

async function click(name: string) {
  const buttons = await screen.findAllByRole("button", { name });
  fireEvent.click(buttons.at(-1)!);
}

describe("Application activity", () => {
  afterEach(() => vi.unstubAllGlobals());

  const shared = [
    { ...row(21, "vaght.booking.rescheduled"), product: "vaght", review: false },
    { ...row(22, "sohbat.report.ready"), product: "sohbat", review: false },
    { ...row(23, "tavan.attempt.scored"), product: "tavan", review: true, revision: 2 },
  ];
  it.each(["fa","en"] as const)("shows one update per product and checks access at click in %s", async (locale) => {
    const messages = (locale === "en" ? en : fa).application;
    const fetchPage = vi.fn(async (path: string) => path.endsWith("/review")
      ? Response.json({ title: "No access" }, {status: 404})
      : Response.json({ items: [row(8)], shared, next_cursor: null }));
    vi.stubGlobal("fetch", fetchPage);
    show(locale);
    const updates = await screen.findByRole("region", {name:messages.shared.title});
    expect(updates.querySelectorAll("time")).toHaveLength(3);
    expect(updates).toHaveTextContent(messages.activity.vaght.booking.rescheduled);
    expect(screen.queryByRole("button",{name:messages.shared.sohbat})).not.toBeInTheDocument();
    expect(updates.querySelectorAll("a")).toHaveLength(0);
    await click(messages.shared.tavan);
    expect(await screen.findByRole("alert")).toHaveTextContent(messages.shared.failed);
    expect(fetchPage.mock.calls[1]?.[0]).toBe("/api/kadr/v1/applications/app_A/shared/item_23/review");
  });

  it("aborts an outstanding report check on an applicant switch", async () => {
    let signal: AbortSignal | undefined;
    vi.stubGlobal("fetch", vi.fn(async (path:string, options:RequestInit) => {
      if (path.endsWith("/review")) {
        signal = options.signal ?? undefined;
        return new Promise<Response>(() => {});
      }
      return Response.json({ items: [row(8)], shared, next_cursor: null });
    }));
    const change = show("en");
    await click(en.application.shared.tavan);
    expect(signal?.aborted).toBe(false);
    change("app_B");
    await waitFor(() => expect(signal?.aborted).toBe(true));
  });

  it.each(["fa", "en"] as const)("reaches a recovered booking on page three and goes back in %s", async (locale) => {
    const { activity, timeline } = (locale === "fa" ? fa : en).application;
    const first = Array.from({ length: 50 }, (_, i) => row(i));
    const second = Array.from({ length: 50 }, (_, i) => row(i + 50, "note.added"));
    const fetchPage = vi.fn(async (path: string) => {
      if (path.endsWith("&cursor=100")) return page([row(100, "vaght.booking.rescheduled")]);
      if (path.endsWith("&cursor=50")) return page(second, "100");
      return page(first, "50");
    });
    vi.stubGlobal("fetch", fetchPage);
    show(locale);
    expect(await screen.findAllByRole("listitem")).toHaveLength(50);
    expect(fetchPage).toHaveBeenCalledOnce();
    await click(timeline.older);
    expect(await screen.findAllByText(activity.note.added)).toHaveLength(50);
    await click(timeline.older);
    expect(await screen.findByText(activity.vaght.booking.rescheduled)).toBeInTheDocument();
    expect(screen.getAllByRole("listitem")).toHaveLength(1);
    expect(screen.queryByRole("button", { name: timeline.older })).not.toBeInTheDocument();
    await click(timeline.newer);
    expect(await screen.findAllByText(activity.note.added)).toHaveLength(50);
    await click(timeline.older);
    await screen.findByText(activity.vaght.booking.rescheduled);
    await click(timeline.latest);
    expect(await screen.findAllByText(activity.application.moved)).toHaveLength(50);
    expect(screen.queryByRole("button", { name: timeline.newer })).not.toBeInTheDocument();
    const base = "/api/kadr/v1/applications/app_A/activity?limit=50";
    expect(fetchPage.mock.calls.map(([path]) => path)).toEqual([
      base, base + "&cursor=50", base + "&cursor=100", base + "&cursor=50", base + "&cursor=100", base,
    ]);
  });

  it("retries the same encoded cursor and clears stale rows if access is revoked", async () => {
    const { activity, timeline } = en.application;
    const fetchPage = vi.fn()
      .mockResolvedValueOnce(page([row(1)], "private+/="))
      .mockResolvedValueOnce(Response.json({}, { status: 503 }))
      .mockResolvedValueOnce(page([row(2, "tavan.attempt.scored")]))
      .mockResolvedValueOnce(page([row(1)]))
      .mockResolvedValueOnce(Response.json({}, { status: 403 }));
    vi.stubGlobal("fetch", fetchPage);
    show("en");
    await click(timeline.older);
    expect(await screen.findByRole("alert")).toHaveTextContent(timeline.loadFailed);
    await click(en.common.retry);
    expect(await screen.findByText(activity.tavan.attempt.scored)).toBeInTheDocument();
    expect(fetchPage.mock.calls[1]?.[0]).toMatch(/&cursor=private%2B%2F%3D$/);
    expect(fetchPage.mock.calls[2]?.[0]).toBe(fetchPage.mock.calls[1]?.[0]);
    await click(timeline.newer);
    await click(timeline.refresh);
    expect(await screen.findByRole("alert")).toHaveTextContent(timeline.unavailable);
    expect(screen.queryByRole("listitem")).not.toBeInTheDocument();
  });

  it("aborts a pending page when changing applications and starts with a clean cursor", async () => {
    const fetchPage = vi.fn()
      .mockResolvedValueOnce(page([row(1)], "50"))
      .mockImplementationOnce(() => new Promise(() => {}))
      .mockResolvedValueOnce(page([]));
    vi.stubGlobal("fetch", fetchPage);
    const changeApplication = show("en");
    await click(en.application.timeline.older);
    await waitFor(() => expect(fetchPage).toHaveBeenCalledTimes(2));
    changeApplication("app_B");
    expect(await screen.findByText(en.application.timeline.empty)).toBeInTheDocument();
    expect(fetchPage.mock.calls[1]?.[1].signal.aborted).toBe(true);
    expect(fetchPage.mock.calls[2]?.[0]).toBe("/api/kadr/v1/applications/app_B/activity?limit=50");
    expect(screen.queryByRole("listitem")).not.toBeInTheDocument();
  });

  it("returns to the first page when the invitation action requests the latest activity", async () => {
    const fetchPage = vi.fn()
      .mockResolvedValueOnce(page([row(1)], "50"))
      .mockResolvedValueOnce(page([row(2, "note.added")]))
      .mockResolvedValueOnce(page([row(3, "sohbat.report.ready")], "50"));
    vi.stubGlobal("fetch", fetchPage);
    const update = show("en");
    await click(en.application.timeline.older);
    await screen.findByText(en.application.activity.note.added);
    update("app_A", 1);
    expect(await screen.findByText(en.application.activity.sohbat.report.ready)).toBeInTheDocument();
    expect(fetchPage.mock.calls[2]?.[0]).toBe("/api/kadr/v1/applications/app_A/activity?limit=50");
    expect(screen.queryByRole("button", { name: en.application.timeline.newer })).not.toBeInTheDocument();
  });
});
