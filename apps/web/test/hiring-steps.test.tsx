import { fireEvent, render, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { expect, it } from "vitest";
import { PanelArt } from "@/components/hiring-scene";

function scene(locale: "en" | "fa") {
  const { container } = render(
    <NextIntlClientProvider locale={locale} timeZone="UTC" messages={{}}>
      <div dir={locale === "fa" ? "rtl" : "ltr"}>
        <button type="button">Nearby</button>
        <PanelArt initial={0} review="pipeline_insights" />
      </div>
    </NextIntlClientProvider>,
  );
  const trigger = container.querySelector<HTMLButtonElement>("button[aria-haspopup=dialog]")!;
  const dialog = container.querySelector<HTMLDialogElement>("dialog")!;
  fireEvent.click(trigger);
  const pins = [...dialog.querySelectorAll<HTMLButtonElement>("button[data-pin]")];
  const labels = [...dialog.querySelectorAll<HTMLButtonElement>("button[aria-pressed]")];
  const description = dialog.querySelector("p[aria-live]")!;
  return { trigger, dialog, pins, labels, description, extra: within(container).getByText("Nearby") };
}

it.each(["en", "fa"] as const)("keeps the %s hiring diagram and its text choices in sync", (lang) => {
  const { dialog, pins, labels, description } = scene(lang);
  expect(dialog.open).toBe(true);
  expect(pins).toHaveLength(3);
  expect(labels).toHaveLength(3);
  expect(description.id).not.toBe("");
  for (const [i, pin] of pins.entries()) {
    expect(pin.getAttribute("aria-label")).toContain(labels[i]!.textContent);
    expect(pin).toHaveAttribute("aria-controls", description.id);
    expect(labels[i]).toHaveAttribute("aria-controls", description.id);
  }
  const explain = (selected: number) => {
    for (const [index, pin] of pins.entries()) {
      expect(pin.getAttribute("aria-current")).toBe(index === selected ? "step" : null);
      expect(labels[index]!.getAttribute("aria-pressed")).toBe(String(index === selected));
    }
    return description.textContent;
  };
  const first = explain(0);
  fireEvent.click(pins[1]!);
  const second = explain(1);
  fireEvent.keyDown(pins[1]!, { key: lang === "fa" ? "ArrowLeft" : "ArrowRight" });
  expect(pins[2]).toHaveFocus();
  const third = explain(2);
  expect(new Set([first, second, third]).size).toBe(3);
  fireEvent.keyDown(pins[2]!, { key: "Home" });
  expect(pins[0]).toHaveFocus();
  expect(explain(0)).toBe(first);
  fireEvent.click(labels[1]!);
  expect(explain(1)).toBe(second);
  fireEvent.keyDown(labels[1]!, { key: "End" });
  expect(labels[2]).toHaveFocus();
  expect(explain(2)).toBe(third);
  fireEvent.keyDown(labels[2]!, { key: "ArrowDown" });
  expect(labels[0]).toHaveFocus();
  expect(explain(0)).toBe(first);
});

it("does not move the step when someone uses a modified shortcut", () => {
  const { trigger, pins, labels } = scene("en");
  expect(pins).toHaveLength(3);
  fireEvent.keyDown(trigger, { key: "ArrowLeft", altKey: true });
  fireEvent.keyDown(pins[0]!, { key: "ArrowRight", shiftKey: true });
  fireEvent.keyDown(labels[0]!, { key: "End", ctrlKey: true });
  expect(labels[0]).toHaveAttribute("aria-pressed", "true");
});

it("recovers focus after closing without stealing it from a later action", () => {
  const { dialog, trigger, extra } = scene("en");
  dialog.removeAttribute("open");
  fireEvent(dialog, new Event("close"));
  expect(trigger).toHaveFocus();
  extra.focus();
  fireEvent(dialog, new Event("close"));
  expect(extra).toHaveFocus();
});
