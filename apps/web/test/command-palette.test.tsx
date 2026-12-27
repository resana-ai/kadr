import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeAll, describe, expect, it, vi } from "vitest";
import { CommandPalette } from "@/components/command-palette";
import en from "@/i18n/messages/en.json";

const push = vi.fn();
let pathname = "/";
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => pathname }));
vi.mock("@/lib/api/browser", () => ({ api: vi.fn(async () => ({ items: [] })) }));

const CORE = "http://core.localhost:8080/copilot";

function show(copilotUrl: string | null, reviewUrl: string | null = null) {
  const close = vi.fn();
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <NextIntlClientProvider locale="en" messages={en}>
        <CommandPalette capabilities={{}} open onOpenChange={close} copilotUrl={copilotUrl} reviewUrl={reviewUrl} />
      </NextIntlClientProvider>
    </QueryClientProvider>,
  );
  return close;
}

describe("CommandPalette", () => {
  beforeAll(() => {
    HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) {
      this.setAttribute("open", "");
    };
    HTMLDialogElement.prototype.close ??= function close(this: HTMLDialogElement) {
      this.removeAttribute("open");
    };
  });

  afterEach(() => {
    vi.restoreAllMocks();
    push.mockReset();
  });

  it("only offers permitted pages and provides a keyboard-accessible close control", () => {
    const close = show(null);
    expect(screen.queryByRole("option", { name: /reports|candidates|offers/i })).toBeNull();
    const search = screen.getByRole("combobox");
    const dismiss = screen.getByRole("button", { name: "Close search" });
    fireEvent.keyDown(search, { key: "Tab" });
    expect(document.activeElement).toBe(dismiss);
    fireEvent.keyDown(dismiss, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(search);
    fireEvent.click(dismiss);
    expect(close).toHaveBeenCalledWith(false);
  });

  it("lists pages only when Kadr runs on its own", () => {
    const close = show(null);
    const options = screen.getAllByRole("option");
    expect(options.every((option) => !option.textContent?.includes("Ask Copilot"))).toBe(true);
    fireEvent.click(options[0] as HTMLElement);
    expect(push).toHaveBeenCalledTimes(1);
    expect(close).toHaveBeenCalledWith(false);
  });

  it("starts with a workspace review and never forwards the search text", () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    const base = "https://core.example/copilot?org=org_06H5K1P585V259SWNFDK6AWE3R";
    show(null, base);
    expect(screen.getAllByRole("option")[0]?.textContent).toContain("AI hiring review");
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "private@example.org" } });
    fireEvent.keyDown(input, { key: "Enter" });
    expect(open).not.toHaveBeenCalled();
    fireEvent.change(input, { target: { value: "market" } });
    fireEvent.click(screen.getByText("Market comparison"));
    expect(open).toHaveBeenCalledWith(
      base + "&lang=en&playbook=market_comparison",
      "_blank",
      "noopener,noreferrer",
    );
  });

  it("leads with questions about the page the person is on", () => {
    pathname = "/reports";
    show(CORE);
    expect(screen.getAllByRole("option")[0]?.textContent).toContain(
      "Where do applicants drop out of our funnel?",
    );
    pathname = "/";
  });

  it("suggests questions on the Resana Hire Stack and asks Copilot in place", () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    const asked = vi.fn();
    const onAsk = (event: Event) => asked((event as CustomEvent).detail);
    window.addEventListener("resana:copilot-ask", onAsk);
    const close = show(CORE);
    const options = screen.getAllByRole("option");
    expect(options[0]?.textContent).toContain("Ask Copilot");
    fireEvent.click(options[0] as HTMLElement);
    expect(asked).toHaveBeenCalledWith({ goal: "How is our hiring pipeline doing this week?" });
    expect(open).not.toHaveBeenCalled();
    expect(push).not.toHaveBeenCalled();
    expect(close).toHaveBeenCalledWith(false);
    window.removeEventListener("resana:copilot-ask", onAsk);
  });

  it("offers to ask what the person typed after the matching pages", () => {
    const asked = vi.fn();
    const onAsk = (event: Event) => asked((event as CustomEvent).detail);
    window.addEventListener("resana:copilot-ask", onAsk);
    show(CORE);
    const input = screen.getByRole("combobox");
    fireEvent.change(input, { target: { value: "Who is waiting for a decision?" } });
    const options = screen.getAllByRole("option");
    const last = options.at(-1) as HTMLElement;
    expect(last.textContent).toContain("Who is waiting for a decision?");
    fireEvent.click(last);
    expect(asked).toHaveBeenCalledWith({ goal: "Who is waiting for a decision?" });
    window.removeEventListener("resana:copilot-ask", onAsk);
  });
});
