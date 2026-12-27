import { fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { expect, test, vi } from "vitest";

import { CopilotStrip } from "@/components/shell/copilot-strip";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

for (const locale of ["en", "fa"] as const) {
  test(`shows questions without submitting them in ${locale}`, () => {
    const messages = locale === "fa" ? fa : en;
    const prompts = ["Question 1", "Question 2", "Question 3"];
    const submit = vi.fn();
    const receive = (event: Event) => submit((event as CustomEvent).detail);
    window.addEventListener("resana:copilot-ask", receive);
    try {
      render(
        <NextIntlClientProvider locale={locale} messages={messages}>
          <CopilotStrip prompts={prompts} />
        </NextIntlClientProvider>,
      );
      const label = messages.shell.copilotSuggests;
      const nav = within(screen.getByRole("navigation", { name: label }));
      const button = nav.getByRole("button", { name: label });
      const id = button.getAttribute("aria-controls")!;
      const panel = document.getElementById(id)!;
      expect(button.getAttribute("aria-expanded")).toBe("false");
      expect(panel.dataset.expanded).toBe("false");
      fireEvent.click(button);
      expect(button.getAttribute("aria-expanded")).toBe("true");
      expect(panel.dataset.expanded).toBe("true");
      expect(submit).not.toHaveBeenCalled();
      fireEvent.click(nav.getByRole("button", { name: "Question 2" }));
      fireEvent.click(nav.getByRole("button", { name: messages.shell.briefPage }));
      expect(submit.mock.calls).toEqual([[{ goal: "Question 2" }], [{ brief: true }]]);
    } finally {
      window.removeEventListener("resana:copilot-ask", receive);
    }
  });
}

