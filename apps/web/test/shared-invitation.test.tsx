import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { SharedInvitation } from "@/components/application/shared-invitation";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const app = {
  id: "app_" + "A".repeat(26),
  status: "active",
  capabilities: { manage: true, view_contact: true },
  candidate: { anonymized: false, contact_hidden: false },
};
const writeText = vi.fn();
const timeline = vi.fn();
const descriptor = Object.getOwnPropertyDescriptor(navigator, "clipboard");
const denied = [
  { ...app, status: "withdrawn" },
  { ...app, capabilities: { manage: false, view_contact: true } },
  { ...app, capabilities: { manage: true, view_contact: false } },
  { ...app, candidate: { ...app.candidate, contact_hidden: true } },
  { ...app, candidate: { ...app.candidate, anonymized: true } },
  { ...app, id: "app_" + "B".repeat(26) },
];

function show(locale: "en" | "fa", subject = app, verify: () => Promise<typeof app | undefined> = async () => app) {
  return render(
    <NextIntlClientProvider locale={locale} messages={locale === "fa" ? fa : en}>
      <SharedInvitation application={subject} applicationId={app.id} onVerify={verify} onTimeline={timeline} />
    </NextIntlClientProvider>,
  );
}

describe("Shared product invitation reference", () => {
  beforeEach(() => {
    writeText.mockReset().mockResolvedValue(undefined);
    timeline.mockReset();
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
  });
  afterEach(() => {
    if (descriptor) Object.defineProperty(navigator, "clipboard", descriptor);
    else Reflect.deleteProperty(navigator, "clipboard");
  });

  it.each(["fa", "en"] as const)("copies only a verified reference and opens activity in %s", async (locale) => {
    const labels = (locale === "fa" ? fa : en).application.sharedInvitation;
    const verify = vi.fn(async () => app);
    show(locale, app, verify);
    fireEvent.click(screen.getByText(labels.title));
    for (const guide of [labels.vaght, labels.sohbat, labels.tavan]) expect(screen.getByText(guide)).toBeInTheDocument();
    expect(writeText).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: labels.copy }));
    expect(await screen.findByText(labels.copied)).toBeInTheDocument();
    expect(verify).toHaveBeenCalledOnce();
    expect(writeText).toHaveBeenCalledWith(`kadr:${app.id}`);
    fireEvent.click(screen.getByRole("button", { name: labels.timeline }));
    expect(timeline).toHaveBeenCalledOnce();
  });

  it("hides restricted, inactive and mismatched applications", () => {
    for (const restricted of denied) {
      const view = show("en", restricted);
      expect(view.container).toBeEmptyDOMElement();
      view.unmount();
    }
  });

  it("does not copy or reveal a stale reference when access changes or refresh fails", async () => {
    const labels = en.application.sharedInvitation;
    for (const fresh of [...denied, undefined]) {
      const view = show("en", app, async () => fresh);
      fireEvent.click(screen.getByText(labels.title));
      fireEvent.click(screen.getByRole("button", { name: labels.copy }));
      expect(await screen.findByText(labels.unavailable)).toBeInTheDocument();
      expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
      expect(writeText).not.toHaveBeenCalled();
      view.unmount();
    }
  });

  it("never falls back to manual copy on an authorization network failure", async () => {
    const labels = en.application.sharedInvitation;
    show("en", app, async () => { throw new Error("offline"); });
    fireEvent.click(screen.getByText(labels.title));
    fireEvent.click(screen.getByRole("button", { name: labels.copy }));
    expect(await screen.findByText(labels.unavailable)).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
    expect(writeText).not.toHaveBeenCalled();
  });

  it("does not overwrite the clipboard after the application panel closes", async () => {
    const labels = en.application.sharedInvitation;
    let release!: () => void;
    const pending = new Promise<typeof app>((resolve) => { release = () => resolve(app); });
    const view = show("en", app, () => pending);
    fireEvent.click(screen.getByText(labels.title));
    fireEvent.click(screen.getByRole("button", { name: labels.copy }));
    view.unmount();
    release();
    await pending;
    expect(writeText).not.toHaveBeenCalled();
  });

  it("selects the reference manually if clipboard permission is denied", async () => {
    const labels = fa.application.sharedInvitation;
    writeText.mockRejectedValueOnce(new Error("Denied"));
    show("fa");
    fireEvent.click(screen.getByText(labels.title));
    fireEvent.click(screen.getByRole("button", { name: labels.copy }));
    const field = await screen.findByRole("textbox", { name: labels.reference });
    expect(field).toHaveFocus();
    expect(field).toHaveValue(`kadr:${app.id}`);
    expect(field).toHaveAttribute("dir", "ltr");
    expect(field).toHaveAttribute("readonly");
    fireEvent.click(screen.getByText(labels.title));
    await waitFor(() => expect(screen.queryByDisplayValue(`kadr:${app.id}`)).not.toBeInTheDocument());
  });
});
