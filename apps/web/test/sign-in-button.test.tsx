import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { SignInButton, SignInLocale } from "@/app/[locale]/signin/signin-button";

const selection = vi.hoisted(() => ({ query: "" }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(selection.query),
}));

it.each([
  ["fa", "", "/fa", "/"],
  ["fa", "/jobs?q=Orchid#filters", "/fa/jobs?q=Orchid#filters", "/jobs?q=Orchid#filters"],
  ["en", "/fa/jobs?q=Orchid", "/jobs?q=Orchid", "/fa/jobs?q=Orchid"],
] as const)("uses the chosen %s sign-in language from %s", (locale, target, here, there) => {
  selection.query = target ? new URLSearchParams({ returnTo: target }).toString() : "";
  render(
    <>
      <SignInButton label="Continue" locale={locale} />
      <SignInLocale locale={locale} />
    </>,
  );
  const button = screen.getByRole("link", { name: "Continue" });
  const language = screen.getByRole("link", { name: locale === "fa" ? "English" : "فارسی" });
  expect(new URL(button.getAttribute("href") ?? "", window.location.href).searchParams.get("returnTo")).toBe(here);
  expect(new URL(language.getAttribute("href") ?? "", window.location.href).searchParams.get("returnTo")).toBe(there);
});
