import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import { Board } from "@/components/pipeline/board";
import en from "@/i18n/messages/en.json";
import type { Card, Job, Pipeline } from "@/lib/types";

vi.mock("@/components/me-context", () => ({ useMe: () => ({ settings: { default_view: "board" } }) }));
vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams(window.location.search) }));
vi.mock("@resana/ui/toast", () => ({ useToast: () => ({}) }));
vi.mock("@/components/pipeline/saved-views", () => ({ SavedViews: () => null }));
vi.mock("@/components/pipeline/bulk-bar", () => ({ BulkBar: () => null }));
vi.mock("@/components/application/application-panel", () => ({
  ApplicationPanel: ({ applicationId }: { applicationId: string }) => <div>Opened {applicationId}</div>,
}));
vi.mock("@/components/application/hire-dialog", () => ({ HireDialog: () => null }));
vi.mock("@/components/application/reject-dialog", () => ({ RejectDialog: () => null }));
vi.mock("@/components/chips", () => ({ BandBadge: () => null }));

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
  document.documentElement.dir = "ltr";
});

function show() {
  vi.stubGlobal("EventSource", class {
    addEventListener() {}
    close() {}
  });
  const job = { id: "job", title: "Designer", capabilities: { move: true } } as unknown as Job;
  const stages = ["Inbox", "Call", "Review"].map(name => ({ id: name, name, category: "applied" }));
  const cards = ["Ava", "Elise", "Nora"].map((name, i) => ({
    id: i === 0 ? "app_A" : name, display_name: name, stage_id: i < 2 ? "Inbox" : "Review", status: "active", source: { type: "manual" }, days_in_stage: 2, knockout_flags: [], votes: { count: 0 },
  })) as unknown as Card[];
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  const board = () => (
    <NextIntlClientProvider locale="en" messages={en} timeZone="UTC">
      <QueryClientProvider client={client}>
        <a href="#overview">Overview</a>
        <Board job={job} initial={{ pipeline: { stages } as unknown as Pipeline, cards }} />
      </QueryClientProvider>
    </NextIntlClientProvider>
  );
  const view = render(board());
  return () => view.rerender(board());
}

it("leaves navigation, filters and modified shortcuts to their own controls", () => {
  show();
  const overview = screen.getByRole("link");
  overview.focus();
  expect(fireEvent.keyDown(overview, { key: "Enter" })).toBe(true);
  expect(screen.queryByText(/Opened/)).toBeNull();
  const input = screen.getByRole("textbox");
  input.focus();
  fireEvent.change(input, { target: { value: "Elise" } });
  expect(document.activeElement).toBe(input);
  const active = screen.getByRole("button", { name: /Elise/ });
  active.focus();
  expect(fireEvent.keyDown(active, { key: "k", ctrlKey: true })).toBe(true);
});

it("moves from the focused card to a populated stage and honors RTL", () => {
  show();
  const first = screen.getByRole("button", { name: /Ava/ });
  const second = screen.getByRole("button", { name: /Elise/ });
  const last = screen.getByRole("button", { name: /Nora/ });
  first.focus();
  fireEvent.keyDown(first, { key: "ArrowDown" });
  expect(document.activeElement).toBe(second);
  fireEvent.keyDown(second, { key: "ArrowRight" });
  expect(document.activeElement).toBe(last);
  document.documentElement.dir = "rtl";
  fireEvent.keyDown(last, { key: "ArrowRight" });
  expect(document.activeElement).toBe(first);
});

it("moves through list rows and opens the focused person", () => {
  show();
  fireEvent.click(screen.getByRole("radio", { name: en.pipeline.list }));
  const first = screen.getByRole("button", { name: "Ava" });
  const second = screen.getByRole("button", { name: "Elise" });
  first.focus();
  fireEvent.keyDown(first, { key: "j" });
  expect(document.activeElement).toBe(second);
  fireEvent.keyDown(second, { key: "o" });
  expect(screen.getByText("Opened Elise")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: en.common.close }));
  expect(second).toHaveFocus();
  expect(window.location.href).not.toContain("app=");
});

it.each(["en", "fa"])("dismisses a linked panel without losing the %s pipeline route", (locale) => {
  const route = `/${locale}/jobs/job/pipeline?tag=a&tag=b`;
  window.history.replaceState(null, "", `${route}&app=app_A#board`);
  const depth = window.history.length;
  const refresh = show();
  expect(screen.getByText("Opened app_A")).toBeInTheDocument();
  fireEvent(screen.getByRole("dialog"), new Event("cancel", { cancelable: true }));
  expect(window.location.pathname + window.location.search + window.location.hash).toBe(`${route}#board`);
  expect(window.history.length).toBe(depth);
  refresh();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.getByRole("button", { name: /Ava/ })).toHaveFocus();
});

it("follows changed links in place and restores search when a card is absent", () => {
  window.history.replaceState(null, "", "?app=app_A");
  const refresh = show();
  window.history.replaceState(null, "", "?app=app_B");
  refresh();
  expect(screen.queryByText("Opened app_A")).toBeNull();
  expect(screen.getByText("Opened app_B")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: en.common.close }));
  refresh();
  expect(screen.getByRole("textbox")).toHaveFocus();
});

it.each(["?app=bad", "?app=app_A&app=app_B"])("ignores an invalid pipeline link %s", (query) => {
  window.history.replaceState(null, "", query);
  show();
  expect(screen.queryByText(/Opened/)).toBeNull();
  expect(window.location.search).toBe(query);
});
