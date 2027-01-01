import { ToastProvider } from "@resana/ui/toast";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, expect, it, vi } from "vitest";
import { MessagesTab } from "@/components/application/messages-tab";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

afterEach(() => vi.unstubAllGlobals());

async function show(locale: "en" | "fa" = "en") {
  const messages = locale === "fa" ? fa : en;
  const labels = messages.messages;
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const post = vi.fn<(path: string, options: RequestInit) => Promise<Response>>();
  const history = vi.fn(async () => Response.json({ items: [] }));
  vi.stubGlobal("fetch", (path: string, options: RequestInit) =>
    options.method === "GET" ? history() : post(path, options),
  );
  function conversation(id: string) {
    return (
      <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Tehran">
        <QueryClientProvider client={client}>
          <ToastProvider>
            <MessagesTab applicationId={id} />
          </ToastProvider>
        </QueryClientProvider>
      </NextIntlClientProvider>
    );
  }
  const { rerender } = render(conversation("app_A"));
  await screen.findByText(labels.empty);
  const button = (name: string) => screen.getByRole("button", { name });
  return {
    labels,
    post,
    history,
    switchTo: (id: string) => rerender(conversation(id)),
    payload: (index: number) => JSON.parse(String(post.mock.calls[index]![1].body)),
    body: () => screen.getByRole("textbox", { name: labels.body }),
    subject: () => screen.getByRole("textbox", { name: labels.subject }),
    notes: () => screen.getByRole("textbox", { name: labels.notes }),
    email: screen.getByRole("checkbox", { name: labels.channel.email }),
    sms: screen.getByRole("checkbox", { name: labels.channel.sms }),
    draft: button(labels.draft),
    send: button(labels.send),
    preview: button(labels.previewButton),
  };
}

function delayed() {
  let resolve!: (response: Response) => void;
  const response = new Promise<Response>((done) => {
    resolve = done;
  });
  return { response, finish: (data: unknown) => act(async () => resolve(Response.json(data))) };
}

function receipt(channel: "email" | "sms") {
  return { items: [{ id: "msg_1", direction: "out", channel, status: "scheduled" }] };
}

function type(field: HTMLElement, value: string) {
  fireEvent.change(field, { target: { value } });
}

it.each(["en", "fa"] as const)(
  "keeps the %s message and offers only the unqueued channel for retry",
  async (locale) => {
    const { post, body, subject, send, labels, email, sms, payload } = await show(locale);
    const queued = locale === "en" ? "email" : "sms";
    const missing = queued === "email" ? "sms" : "email";
    post
      .mockResolvedValueOnce(Response.json(receipt(queued)))
      .mockResolvedValueOnce(Response.json(receipt(missing)));
    type(subject(), "Our next interview");
    type(body(), "Please confirm the time.");
    fireEvent.click(sms);
    expect(screen.getByText(labels.channelHint)).toBeVisible();
    fireEvent.click(send);
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(
      labels.partial
        .replace("{queued}", labels.channel[queued])
        .replace("{missing}", labels.channel[missing]),
    );
    expect(screen.queryByText(labels.sent)).toBeNull();
    expect(body()).toHaveValue("Please confirm the time.");
    expect(queued === "email" ? email : sms).not.toBeChecked();
    expect(missing === "sms" ? sms : email).toBeChecked();
    expect(post).toHaveBeenCalledOnce();
    expect(payload(0).channels).toEqual(["email", "sms"]);
    fireEvent.click(send);
    expect(await screen.findByText(labels.sent)).toBeVisible();
    expect(payload(1)).toMatchObject({
      channels: [missing],
      subject: missing === "email" ? "Our next interview" : null,
      body: "Please confirm the time.",
    });
    expect(body()).toHaveValue("");
    expect(alert).not.toBeInTheDocument();
  },
);

it("preserves later edits when the earlier send finishes", async () => {
  const { post, send, draft, preview, labels, body, subject, payload, history } = await show();
  const pending = delayed();
  post.mockReturnValueOnce(pending.response);
  type(body(), "Here is the interview link.");
  fireEvent.click(send);
  expect([send, draft, preview].every((button) => button.hasAttribute("disabled"))).toBe(true);
  type(subject(), "A separate update");
  type(body(), "Can we move the meeting to Monday?");
  await pending.finish(receipt("email"));
  expect(await screen.findByText(labels.sent)).toBeVisible();
  expect(body()).toHaveValue("Can we move the meeting to Monday?");
  expect(subject()).toHaveValue("A separate update");
  expect(payload(0).body).toBe("Here is the interview link.");
  expect(post).toHaveBeenCalledOnce();
  expect(history).toHaveBeenCalledTimes(2);
});

it.each(["lost response", "empty result", "unexpected channel"])(
  "keeps the draft on %s and asks for a history check",
  async (outcome) => {
    const { post, send, labels, body, history } = await show();
    if (outcome === "lost response") post.mockRejectedValueOnce(new Error("offline"));
    else
      post.mockResolvedValueOnce(
        Response.json(outcome === "empty result" ? { items: [] } : receipt("sms")),
      );
    type(body(), "Please pick a time.");
    fireEvent.click(send);
    expect(await screen.findByRole("alert")).toHaveTextContent(labels.checkHistory);
    expect(screen.queryByText(labels.sent)).toBeNull();
    expect(body()).toHaveValue("Please pick a time.");
    expect(post).toHaveBeenCalledOnce();
    expect(history).toHaveBeenCalledTimes(2);
  },
);

it("retries only the history read after an uncertain send and a failed refresh", async () => {
  const { post, send, body, history, labels } = await show();
  post.mockRejectedValueOnce(new Error("offline"));
  history.mockResolvedValueOnce(Response.json({ title: "Unavailable" }, { status: 503 }));
  type(body(), "Please confirm your interview.");
  fireEvent.click(send);
  expect(await screen.findByText(labels.historyFailed)).toBeVisible();
  expect(screen.getByText(labels.checkHistory)).toBeVisible();
  expect(screen.queryByText(labels.empty)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: labels.retryHistory }));
  expect(await screen.findByText(labels.empty)).toBeVisible();
  expect(screen.queryByText(labels.historyFailed)).toBeNull();
  expect(history).toHaveBeenCalledTimes(3);
  expect(post).toHaveBeenCalledOnce();
  expect(body()).toHaveValue("Please confirm your interview.");
});

it("keeps the selected channel and shows a definite refusal separately from an uncertain send", async () => {
  const { post, send, body, email, sms, labels } = await show("fa");
  post.mockResolvedValueOnce(Response.json({ detail: "No phone number" }, { status: 422 }));
  fireEvent.click(sms);
  fireEvent.click(email);
  type(body(), "لطفاً زمان مصاحبه را تأیید کنید.");
  fireEvent.click(send);
  expect(await screen.findByText("No phone number")).toBeVisible();
  expect(screen.queryByText(labels.sent)).toBeNull();
  expect(screen.queryByText(labels.checkHistory)).toBeNull();
  expect(body()).toHaveValue("لطفاً زمان مصاحبه را تأیید کنید.");
  expect(sms).toBeChecked();
  expect(email).not.toBeChecked();
  expect(send).toBeEnabled();
  expect(post).toHaveBeenCalledOnce();
});

it("does not replace newer work with a delayed draft or an empty standard template", async () => {
  const { post, body, notes, draft, send, labels } = await show();
  const pending = delayed();
  post
    .mockReturnValueOnce(pending.response)
    .mockResolvedValueOnce(Response.json({ available: false, body: "" }));
  type(body(), "Old draft");
  fireEvent.click(draft);
  expect(send).toBeDisabled();
  type(notes(), "Change the meeting time.");
  type(body(), "Meet us at noon.");
  await pending.finish({ body: "Old proposal", available: true, model: "test" });
  expect(await screen.findByText(labels.keptChanges)).toBeVisible();
  expect(body()).toHaveValue("Meet us at noon.");
  fireEvent.click(draft);
  expect(await screen.findByText(labels.noDraft)).toBeVisible();
  expect(body()).toHaveValue("Meet us at noon.");
  expect(screen.queryByText(labels.assistantUnavailable)).toBeNull();
});

it("never shows a preview for a different message, including a late response", async () => {
  const { body, subject, preview, post, payload, sms } = await show();
  const pending = delayed();
  post.mockReturnValueOnce(pending.response);
  type(body(), "First version");
  fireEvent.click(preview);
  type(body(), "Second version");
  await pending.finish({ channel: "email", body: "Stale preview" });
  await waitFor(() => expect(preview).toBeEnabled());
  expect(screen.queryByText("Stale preview")).toBeNull();
  post.mockResolvedValueOnce(Response.json({ channel: "email", body: "Email preview" }));
  post.mockResolvedValueOnce(Response.json({ channel: "sms", body: "SMS preview" }));
  type(subject(), "Only for email");
  fireEvent.click(sms);
  fireEvent.click(preview);
  expect(await screen.findByText("Email preview")).toBeVisible();
  expect(screen.getByText("SMS preview")).toBeVisible();
  expect(payload(1)).toMatchObject({ channel: "email", subject: "Only for email" });
  expect(payload(2)).toMatchObject({ channel: "sms", subject: null });
  type(subject(), "Updated subject");
  expect(screen.queryByText("Email preview")).toBeNull();
  expect(screen.queryByText("SMS preview")).toBeNull();
});

it("keeps an earlier applicant’s pending draft out of the next conversation", async () => {
  const { body, post, draft, switchTo, labels } = await show();
  const pending = delayed();
  post.mockReturnValueOnce(pending.response);
  type(body(), "First applicant");
  fireEvent.click(draft);
  expect(post.mock.calls[0]![0]).toBe("/api/kadr/v1/applications/app_A/messages/draft");
  switchTo("app_B");
  await screen.findByText(labels.empty);
  expect(body()).toHaveValue("");
  type(body(), "Second applicant");
  await pending.finish({ body: "First applicant's reply", available: true, model: "test" });
  expect(body()).toHaveValue("Second applicant");
});
