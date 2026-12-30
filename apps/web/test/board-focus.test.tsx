import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import { Board } from "@/components/pipeline/board";
import en from "@/i18n/messages/en.json";
import type { Card, Job, Pipeline } from "@/lib/types";

vi.mock("@/components/me-context", () => ({ useMe: () => ({ settings: { default_view: "board" } }) }));
vi.mock("@resana/ui/toast", () => ({ useToast: () => ({}) }));
vi.mock("@/components/pipeline/saved-views", () => ({ SavedViews: () => null }));
vi.mock("@/components/pipeline/bulk-bar", () => ({ BulkBar: () => null }));
vi.mock("@/components/application/application-panel", () => ({
  ApplicationPanel: ({ applicationId }: { applicationId: string }) => <div>Opened {applicationId}</div>,
}));
vi.mock("@/components/application/hire-dialog", () => ({ HireDialog: () => null }));
vi.mock("@/components/application/reject-dialog", () => ({ RejectDialog: () => null }));
vi.mock("@/components/chips", () => ({ BandBadge: () => null }));
vi.mock("@resana/ui/dialog", () => ({ Dialog: ({ open, children }: { open: boolean; children: React.ReactNode }) => open ? children : null }));

afterEach(() => {
  vi.unstubAllGlobals();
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
    id: name, display_name: name, stage_id: i < 2 ? "Inbox" : "Review", status: "active", source: { type: "manual" }, days_in_stage: 2, knockout_flags: [], votes: { count: 0 },
  })) as unknown as Card[];
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  render(
    <NextIntlClientProvider locale="en" messages={en} timeZone="UTC">
      <QueryClientProvider client={client}>
        <a href="#overview">Overview</a>
        <Board job={job} initial={{ pipeline: { stages } as unknown as Pipeline, cards }} />
      </QueryClientProvider>
    </NextIntlClientProvider>,
  );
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
});
