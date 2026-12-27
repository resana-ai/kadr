import { render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it } from "vitest";
import { TemplatesSettings, type Template } from "@/components/settings/templates";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

function template(channel: "email" | "sms", kind: string): Template {
  return {
    id: kind + channel,
    channel,
    kind,
    locale: channel === "email" ? "fa" : "en",
    name: kind,
    subject: null,
    body: "Draft",
    scope: "org",
    is_default: true,
    active: true,
    variables: [],
  };
}

describe("Template card language", () => {
  it.each(["en", "fa"] as const)("names the channel in %s while retaining the template language", (locale) => {
    const messages = locale === "fa" ? fa : en;
    const title = locale === "fa" ? "دریافت درخواست" : "Application received";
    render(
      <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
        <TemplatesSettings templates={[
          template("email", "ack"),
          template("sms", "ack"),
          template("email", "partner_note"),
        ]} />
      </NextIntlClientProvider>,
    );
    const group = within(screen.getByRole("region", { name: title }));
    const [mail, sms] = group.getAllByRole("listitem");
    if (!mail || !sms) throw new Error("Both communication channels should be available");
    expect(within(mail).getByText(messages.messages.channel.email)).toBeVisible();
    expect(within(mail).getByText("فارسی")).toBeVisible();
    expect(within(sms).getByText(messages.messages.channel.sms)).toBeVisible();
    expect(within(sms).getByText("English")).toBeVisible();
    expect(within(mail).getByRole("button", { name: new RegExp(messages.settings.templates.edit) })).toBeVisible();
    expect(screen.getByRole("heading", { name: "partner note" })).toBeVisible();
  });
});
