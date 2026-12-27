import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ImportIssues, issueCsv } from "@/components/imports/import-issues";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/browser", () => ({ api }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({}) }));

const issues = Array.from({ length: 21 }, (_, index) => ({
  row: index + 1,
  file: "private/directory/scan-" + index + ".pdf",
  error: "internal server detail",
  code: index === 0 ? "unrecognized" : index === 20 ? "missing_contact" : "unreadable",
}));

function show(locale: "en" | "fa") {
  const messages = locale === "fa" ? fa : en;
  render(
    <NextIntlClientProvider locale={locale} messages={messages}>
      <ImportIssues id="imp_1" count={21} initial={issues.slice(0, 20)} />
    </NextIntlClientProvider>,
  );
  fireEvent.click(screen.getByText(new RegExp(messages.imports.errors)));
  return messages.imports;
}

describe("import recovery", () => {
  beforeEach(() => {
    api.mockReset();
  });

  it.each(["en", "fa"] as const)("shows file, row and localized next steps in %s", async (locale) => {
    const copy = show(locale);
    expect(screen.getByText(copy.recovery.other)).toBeInTheDocument();
    expect(screen.getByText("scan-0.pdf").closest("li")).toHaveTextContent(locale === "en" ? "Row 1" : "ردیف");
    expect(screen.queryByText(/internal server detail|private|scan-20\.pdf/)).toBeNull();
    expect(api).not.toHaveBeenCalled();
    api.mockResolvedValue({ id: "imp_1", issue_count: 21, errors: issues });
    fireEvent.click(screen.getByRole("button", { name: copy.more }));
    expect(await screen.findByText("scan-20.pdf")).toBeInTheDocument();
    expect(screen.getByText(copy.recovery.missing_contact)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: copy.more })).toBeNull();
    expect(api).toHaveBeenCalledWith("/v1/imports/imp_1");
  });

  it("does not download a denied, mismatched or incomplete report", async () => {
    const copy = show("en");
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const fresh = { id: "imp_1", issue_count: 21, errors: issues };
    api.mockRejectedValueOnce(new Error("private endpoint"))
      .mockResolvedValueOnce({ ...fresh, id: "imp_other" })
      .mockResolvedValueOnce({ ...fresh, errors: issues.slice(1) });
    try {
      for (let i = 0; i < 3; i += 1) {
        fireEvent.click(screen.getByRole("button", { name: copy.report }));
        expect(await screen.findByRole("alert")).toHaveTextContent(copy.reportFailed);
        expect(screen.queryByText(/private endpoint/)).toBeNull();
      }
      expect(api).toHaveBeenCalledTimes(3);
      expect(download).not.toHaveBeenCalled();
    } finally {
      download.mockRestore();
    }
  });

  it("requests fresh access before downloading every issue in one report", async () => {
    const copy = show("en");
    const create = vi.fn(() => "blob:local-issues");
    const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    const NativeURL = URL;
    vi.stubGlobal("URL", class extends NativeURL {
      static override createObjectURL = create;
      static override revokeObjectURL = vi.fn();
    });
    api.mockResolvedValue({ id: "imp_1", issue_count: 21, errors: issues });
    try {
      fireEvent.click(screen.getByRole("button", { name: copy.more }));
      await screen.findByText("scan-20.pdf");
      const button = screen.getByRole("button", { name: copy.report });
      fireEvent.click(button);
      await waitFor(() => expect(download).toHaveBeenCalledOnce());
      expect(create).toHaveBeenCalledWith(expect.any(Blob));
      expect(api).toHaveBeenCalledTimes(2);
      expect(api).toHaveBeenLastCalledWith("/v1/imports/imp_1");
    } finally {
      vi.unstubAllGlobals();
      download.mockRestore();
    }
  });

  it("exports all localised advice, stripping directories and escaping spreadsheet inputs", () => {
    const names = [" =3+9.txt", "+4.txt", "-1.txt", "@name.txt", 'حافظ,"نمونه".pdf', "url?private"];
    const text = issueCsv(
      ["ردیف", "فایل", "پیشنهاد"],
      names.map((file, index) => ({ file: "directory/" + file, row: index + 1 })),
      () => fa.imports.recovery.missing_contact,
    );
    expect(text.startsWith("\uFEFF")).toBe(true);
    expect(text.split("\r\n")).toHaveLength(names.length + 2);
    for (const name of names.slice(0, 4)) expect(text).toContain("\"'" + name.trim() + '"');
    expect(text).toContain('"حافظ,""نمونه"".pdf"');
    expect(text).toContain(fa.imports.recovery.missing_contact);
    expect(text).not.toMatch(/directory|private/);
  });
});
