import { fireEvent, render } from "@testing-library/react";
import { expect, it } from "vitest";
import { SettingsMenu } from "@/components/settings-menu";

it.each([
  ["Settings", "Plan and billing", "Members", "en"],
  ["تنظیمات", "طرح و پرداخت", "اعضا", "fa"],
])("keeps the selected section on the menu and returns focus in %s", (label, current, other, locale) => {
  function menu(selected: string) {
    return (
      <div dir={locale === "fa" ? "rtl" : "ltr"}>
        <SettingsMenu label={label} current={selected}>
          <a href="#team">{other}</a>
          <a href="#plan" aria-current="page">{current}</a>
        </SettingsMenu>
        <button type="button">Help</button>
      </div>
    );
  }
  const { container, rerender } = render(menu(current));
  const nav = container.querySelector("nav")!;
  const panel = nav.querySelector("details")!;
  const trigger = panel.querySelector("summary")!;
  const section = panel.querySelector<HTMLAnchorElement>("a[aria-current]")!;
  expect(nav.getAttribute("aria-label")).toBe(label);
  expect(trigger.textContent).toBe(current);
  expect(panel.open).toBe(false);
  fireEvent.click(trigger);
  expect(panel.open).toBe(true);
  section.focus();
  fireEvent.keyDown(section, { key: "Escape" });
  expect(panel.open).toBe(false);
  expect(document.activeElement).toBe(trigger);
  fireEvent.click(trigger);
  section.focus();
  container.querySelector("button")!.focus();
  expect(panel.open).toBe(false);
  fireEvent.click(trigger);
  rerender(menu(other));
  expect(nav.querySelector("summary")!.textContent).toBe(other);
  expect(nav.querySelector("details")!.open).toBe(false);
});
