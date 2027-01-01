import { Dialog } from "@resana/ui/dialog";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { beforeEach, expect, it, vi } from "vitest";
import { TagEditor } from "@/components/application/tag-editor";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { api } from "@/lib/api/browser";

vi.mock("@/lib/api/browser", () => ({ api: vi.fn() }));
vi.mock("@resana/ui/toast", () => ({ useToast: () => ({ push: vi.fn() }) }));

beforeEach(() => {
  vi.clearAllMocks();
});

function edit(locale: "en" | "fa") {
  const messages = locale === "fa" ? fa : en;
  const onChanged = vi.fn();
  render(
    <NextIntlClientProvider locale={locale} messages={messages} timeZone="UTC">
      <Dialog open onClose={vi.fn()} title="Application" side>
        <TagEditor applicationId="app_1" tags={["ready"]} version={2} editable onChanged={onChanged} />
        <button type="button">Next</button>
      </Dialog>
    </NextIntlClientProvider>,
  );
  const launcher = () => screen.getByRole("button", { name: messages.tags.add });
  fireEvent.click(launcher());
  const input = screen.getByRole("textbox", { name: messages.tags.new });
  expect(input).toHaveFocus();
  fireEvent.change(input, { target: { value: "New label" } });
  return { input, launcher, onChanged };
}

it.each(["en", "fa"] as const)("cancels the tag without dismissing the application in %s", (locale) => {
  const { input, launcher, onChanged } = edit(locale);
  expect(fireEvent.keyDown(input, { key: "Escape" })).toBe(false);
  expect(launcher()).toHaveFocus();
  expect(fireEvent.keyDown(launcher(), { key: "Escape" })).toBe(true);
  fireEvent.click(launcher());
  expect(screen.getByRole("textbox")).toHaveValue("");
  expect(api).not.toHaveBeenCalled();
  expect(onChanged).not.toHaveBeenCalled();
});

it.each(["Enter", "blur"])("saves one tag with %s and respects focus movement", async (key) => {
  const { input, launcher, onChanged } = edit("en");
  const next = screen.getByRole("button", { name: "Next" });
  if (key === "Enter") fireEvent.keyDown(input, { key });
  else act(() => next.focus());
  await waitFor(() => expect(onChanged).toHaveBeenCalledOnce());
  expect(api).toHaveBeenCalledOnce();
  expect(api).toHaveBeenCalledWith("/v1/applications/app_1", expect.objectContaining({
    method: "PATCH", body: { tags: ["ready", "new-label"] },
  }));
  expect(key === "Enter" ? launcher() : next).toHaveFocus();
});
