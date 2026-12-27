import { fireEvent, render, screen } from "@testing-library/react";
import { createTranslator } from "next-intl";
import { expect, it, vi } from "vitest";
import { PlanSettings } from "@/components/settings/plan";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";
import type { Me } from "@/lib/types";

const current = vi.hoisted(() => ({ locale: "en" as "en" | "fa" }));

vi.mock("next-intl/server", () => ({
  getLocale: async () => current.locale,
  getTranslations: async () =>
    createTranslator({
      locale: current.locale,
      messages: (current.locale === "fa" ? fa : en).settings.plan,
    }),
}));

it.each(["en", "fa"] as const)(
  "includes held screenings and live counts without assuming a free plan in %s",
  async (locale) => {
    current.locale = locale;
    const t = (locale === "fa" ? fa : en).settings.plan;
    const plan = {
      plan: "kadr-growth",
      usage: { ai_screening: 99, active_jobs: 0 },
      reserved: { ai_screening: 1 },
      limits: { ai_screenings_month: 100, active_jobs: 1, seats: 10 },
    };
    const org = { name: "Test team", plan: "free" };
    const counts = { active_jobs: 1, seats: null };
    const view = render(
      await PlanSettings({
        me: { org, plan } as unknown as Me,
        counts,
        billingUrl: "/orgs/current/billing",
      }),
    );
    expect(screen.getAllByText(t.atLimit)).toHaveLength(2);
    expect(screen.getByText(t.unknown)).toBeTruthy();
    expect(screen.getByRole("link", { name: t.manage }).getAttribute("href")).toBe(
      "/orgs/current/billing",
    );
    fireEvent.click(screen.getByText(t.compare));
    expect(screen.getByText(t.prices.team)).toBeTruthy();
    expect(screen.getByText(t.prices.growth)).toBeTruthy();
    view.rerender(await PlanSettings({ me: { org, plan: null } as Me, counts, billingUrl: null }));
    expect(screen.getByText(t.unknown)).toBeTruthy();
    expect(screen.getByRole("status").textContent).toContain(t.unavailable);
    expect(screen.queryByRole("link", { name: t.manage })).toBeNull();
    expect(screen.getByRole("link", { name: t.refresh }).getAttribute("href")).toBe(
      locale === "fa" ? "/fa/settings/plan" : "/settings/plan",
    );
  },
);
