import { render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { PropsWithChildren } from "react";
import { describe, expect, it, vi } from "vitest";
import { HistoryFilters, HistoryPager } from "@/components/history-controls";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import { historySearch, OFFER_GROUPS } from "@/lib/history-search";

vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, rel, children }: PropsWithChildren<{ href: string; rel?: string }>) =>
    <a href={href} rel={rel}>{children}</a>,
}));

vi.mock("next/form", () => ({
  default: ({ children }: PropsWithChildren) => <form role="search">{children}</form>,
}));

const input = { q: " مهندس ۴۲ & Data ", page: "11", file_type: "zip", status: "attention", person: "private" };

function query(path: string) {
  return Object.fromEntries(new URL(path, "http://localhost").searchParams);
}

describe("history filters", () => {
  it("sends a bounded, localized filter to the API and carries only expected fields on the way back", () => {
    const search = historySearch("imports", input);
    expect(query(search.api)).toEqual({
      q: input.q.trim(), status: "attention", file_type: "zip", limit: "10", cursor: "100",
    });
    expect(query(search.href(12))).toEqual({
      q: input.q.trim(), status: "attention", file_type: "zip", page: "12",
    });
    expect(historySearch("imports", query(search.href(1))).api).not.toContain("cursor=");
  });

  it("keeps the offer page through details and restarts at the first result after a tab change", () => {
    const search = historySearch("offers", { ...input, show: "closed", page: "9" });
    expect(query(search.api)).toEqual({
      q: input.q.trim(), status: OFFER_GROUPS.closed, limit: "25", cursor: "200",
    });
    const detail = search.href(search.page, "/offers/ofr_1");
    expect(query(detail)).toEqual({ q: input.q.trim(), show: "closed", page: "9" });
    const back = historySearch("offers", query(detail));
    expect(back.href(back.page)).toBe(search.href(9));
    const nextTab = historySearch("offers", query(search.href(1, "/offers", "all")));
    expect(query(nextTab.api)).toEqual({ q: input.q.trim(), limit: "25" });
    const active = historySearch("offers", query(search.href(1, "/offers", "open")));
    expect(query(active.api)).toEqual({ q: input.q.trim(), status: OFFER_GROUPS.open, limit: "25" });
  });

  it.each(["offers", "imports"] as const)("keeps later arrivals off subsequent %s pages until refreshed", (section) => {
    const stamp = "2026-12-29T05:14:45.123456+00:00";
    const original = historySearch(section, { q: "مهندس" });
    const next = historySearch(section, query(original.href(2, undefined, undefined, stamp)));
    expect(query(next.api).through).toBe(stamp);
    expect(query(next.href(1)).through).toBe(stamp);
    expect(query(next.href(1, undefined, undefined, null))).toEqual({ q: "مهندس" });
    expect(query(next.href(3, undefined, undefined, "2024-03-03T00:00:00Z")).through).toBe(stamp);
    if (section === "offers") expect(query(next.href(1, "/offers", "closed")).through).toBeUndefined();
    const oldPage = historySearch(section, { page:"5" });
    expect(query(oldPage.href(6, undefined, undefined, stamp)).through).toBeUndefined();
    for (const through of ["2025-02-31T00:00:00Z", "2026-01-01", "private", [stamp,stamp]]) {
      const rejected = historySearch(section, { through });
      expect(rejected.invalid).toBe(true);
      expect(query(rejected.api).through).toBeUndefined();
    }
  });

  it("discards duplicate, malformed and excessive values without putting them in the next URL", () => {
    for (const page of ["0", "0002", "-1", "1.5", "40000001", ["4", "5"]]) {
      const search = historySearch("offers", { page, q: "a".repeat(121), show: "__proto__" });
      expect(search.invalid).toBe(true);
      expect(query(search.api)).toEqual({ status: OFFER_GROUPS.open, limit: "25" });
      expect(search.href(search.page)).toBe("/offers");
    }
    const bad = historySearch("imports", { q: ["private", "public"], status: "failed", file_type: "pdf" });
    expect(bad.href(1)).toBe("/imports");
    expect(bad.invalid).toBe(true);
  });

  it.each(["imports", "offers"] as const)("distinguishes a new %s list from an empty search or snapshot", (section) => {
    expect(historySearch(section, {}).pristine).toBe(true);
    expect(historySearch(section, { q: " " }).pristine).toBe(true);
    for (const params of [
      { q: "support" },
      { through: "2026-12-24T09:00:00Z" },
      { through: "invalid" },
      { page: "2" },
      { q: ["a", "b"] },
    ]) {
      expect(historySearch(section, params).pristine).toBe(false);
    }
    expect(historySearch("imports", { status: "attention" }).pristine).toBe(false);
    expect(historySearch("imports", { file_type: "zip" }).pristine).toBe(false);
  });

  it.each(["en", "fa"] as const)("labels all filters and preserves the search across adjacent pages in %s", (locale) => {
    const messages = locale === "en" ? en : fa;
    const t = messages.historySearch;
    const search = historySearch("imports", input);
    render(
      <NextIntlClientProvider locale={locale} messages={messages}>
        <HistoryFilters search={search} />
        <HistoryPager search={search} total={128} next="110" empty={false} />
      </NextIntlClientProvider>,
    );
    expect(screen.getByRole("searchbox", { name: t.title })).toHaveValue(input.q.trim());
    expect(screen.getByRole("combobox", { name: t.file })).toHaveValue("zip");
    expect(screen.getByRole("combobox", { name: t.status })).toHaveValue("attention");
    const fields = Object.fromEntries(new FormData(screen.getByRole("search") as HTMLFormElement));
    expect(fields).toEqual({ q: input.q.trim(), status: "attention", file_type: "zip" });
    expect(screen.getByRole("link", { name: t.previous })).toHaveAttribute("href", search.href(10));
    expect(screen.getByRole("link", { name: t.next })).toHaveAttribute("href", search.href(12));
    expect(screen.getByRole("link", { name: t.reset })).toHaveAttribute("href", "/imports");
  });

  it.each(["en", "fa"] as const)("recovers from a removed offer page without losing the filter in %s", (locale) => {
    const messages = locale === "en" ? en : fa;
    const t = messages.historySearch;
    const search = historySearch("offers", { ...input, show: "closed" });
    render(
      <NextIntlClientProvider locale={locale} messages={messages}>
        <HistoryFilters search={search} />
        <HistoryPager search={search} total={200} next={null} empty />
      </NextIntlClientProvider>,
    );
    expect(screen.getByRole("status")).toHaveTextContent(t.stale);
    expect(screen.getByRole("link", { name: t.first })).toHaveAttribute("href", search.href(1));
    expect(screen.getByRole("link", { name: t.reset })).toHaveAttribute("href", "/offers?show=closed");
    expect(screen.queryByRole("link", { name: t.next })).toBeNull();
    expect(screen.queryByRole("link", { name: t.previous })).toBeNull();
    const fields = Object.fromEntries(new FormData(screen.getByRole("search") as HTMLFormElement));
    expect(fields).toEqual({ q: input.q.trim(), show: "closed" });
  });
});
