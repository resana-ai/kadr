import { within } from "@testing-library/react";
import Link from "next/link";
import { NextIntlClientProvider } from "next-intl";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { HiringScene } from "@/components/hiring-scene";

it.each([
  ["en", "Sign in with Resana"],
  ["fa", "ورود با رسانا"],
])("identifies the primary %s sign-in link before hydration", (locale, label) => {
  const page = document.createElement("main");
  page.innerHTML = renderToStaticMarkup(
    <NextIntlClientProvider locale={locale} timeZone="UTC" messages={{}}>
      <HiringScene
        brand="Kadr"
        controls={null}
        cta={<Link href="/signin">{label}</Link>}
        resources={null}
        locale={locale}
        market={undefined}
        companionUrls={[undefined, undefined]}
      />
    </NextIntlClientProvider>,
  );
  document.body.append(page);
  try {
    const heading = within(page).getByRole("heading", { level: 1 });
    const introduction = within(page).getByRole("region", { name: heading.textContent ?? "" });
    expect(introduction.contains(heading)).toBe(true);
    expect(within(introduction).getByRole("link", { name: label })).toHaveAttribute("href", "/signin");
  } finally {
    page.remove();
  }
});
