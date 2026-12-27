import { ToastProvider } from "@resana/ui/toast";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ContactReview } from "@/components/candidates/contact-review";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const refresh = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ refresh }) }));
const fetcher = vi.fn<typeof fetch>();

function mount(language: "en" | "fa", editable = true) {
  vi.stubGlobal("fetch", fetcher);
  const messages = language === "fa" ? fa : en;
  render(
    <NextIntlClientProvider locale={language} messages={messages}>
      <ToastProvider>
        <ContactReview
          candidateId="cand_demo"
          version={11}
          kind="email"
          current={["unconfirmed@example.test"]}
          editable={editable}
        />
      </ToastProvider>
    </NextIntlClientProvider>,
  );
  return messages.candidates.review;
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

describe("Contact review", () => {
  it.each(["en", "fa"] as const)("requires a deliberate review and sends only one correction in %s", async (language) => {
    const t = mount(language);
    const entry = screen.getByLabelText(t.checkEmail);
    expect(entry).toHaveValue("");
    expect(entry).not.toHaveAttribute("name");
    expect(screen.queryByRole("link")).toBeNull();
    expect(fetcher).not.toHaveBeenCalled();
    fetcher.mockResolvedValueOnce(Response.json({ version: 12 }));
    fireEvent.change(entry, { target: { value: "checked@example.test" } });
    const submit = screen.getByRole("button", { name: t.confirm });
    fireEvent.click(submit);
    fireEvent.click(submit);
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(fetcher).toHaveBeenCalledTimes(1);
    const [url, request] = fetcher.mock.calls[0]!;
    expect(url).toBe("/api/kadr/v1/candidates/cand_demo");
    expect(request?.method).toBe("PATCH");
    expect(JSON.parse(String(request?.body))).toEqual({
      review_contact: "email",
      review_version: 11,
      add_email: "checked@example.test",
    });
    expect(entry).toHaveValue("");
    expect(screen.getByText(t.verified)).toBeInTheDocument();
  });

  it("requires a refresh after another reviewer changed this profile", async () => {
    const t = mount("fa");
    fetcher.mockResolvedValueOnce(Response.json({
      code: "KADR_CONTACT_REVIEW_STALE", status: 409, detail: "private error data",
    }, { status: 409 }));
    fireEvent.change(screen.getByLabelText(t.checkEmail), { target: { value: "verified@example.test" } });
    fireEvent.click(screen.getByRole("button", { name: t.confirm }));
    expect(await screen.findByRole("alert")).toHaveTextContent(t.stale);
    expect(screen.queryByText("private error data")).toBeNull();
    expect(screen.queryByText(t.confirm)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: t.reload }));
    expect(refresh).toHaveBeenCalledTimes(1);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("does not offer a contact link or a confirmation to a reader", () => {
    const t = mount("en", false);
    expect(screen.getByText(t.ask)).toBeInTheDocument();
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    expect(fetcher).not.toHaveBeenCalled();
  });
});

