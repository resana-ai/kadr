import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ImportWizard, uploadWithProgress } from "@/components/imports/import-wizard";
import en from "@/i18n/messages/en.json";
import fa from "@/i18n/messages/fa.json";

const { api, key, toast, refresh } = vi.hoisted(() => ({
  api: vi.fn(),
  key: vi.fn(),
  toast: vi.fn(),
  refresh: vi.fn(),
}));
vi.mock("@/lib/api/browser", () => ({ api, newIdempotencyKey: key }));
vi.mock("@/i18n/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@resana/ui/toast", () => ({ useToast: () => ({ push: toast }) }));
vi.mock("@/components/job-picker", () => ({
  JobPicker: ({ onPick }: { onPick: (item: { id: string }) => void }) => (
    <button onClick={() => onPick({ id: "job_1" })}>Select role</button>
  ),
}));

function sheet(name: string) {
  const content = "name,email\n" + name + ",contact@example.org";
  const file = new File([content], name + ".csv", { type: "text/csv" });
  Object.defineProperty(file, "text", { value: async () => content });
  return file;
}

function show(zipLimit: number | null | undefined = 200) {
  render(
    <NextIntlClientProvider locale="en" messages={en}>
      <ImportWizard zipLimit={zipLimit} />
    </NextIntlClientProvider>,
  );
  expect(screen.getByLabelText(en.imports.file)).toBeDisabled();
  fireEvent.click(screen.getByText("Select role"));
  return {
    start: screen.getByRole("button", { name: en.imports.start }),
    select: (file: File) => fireEvent.change(screen.getByLabelText(en.imports.file), { target: { files: [file] } }),
  };
}

const preview = (name: string) => ({ total: 1, rows: [{ name, email: "contact@example.org" }], columns: ["name", "email"] });

function setUpload(status: number, responseText: string, event: string) {
  const send = vi.fn(function (this: Record<string, () => void>) {
    this[event]?.();
  });
  vi.stubGlobal("XMLHttpRequest", class {
    status = status;
    responseText = responseText;
    upload = {};
    open = vi.fn();
    setRequestHeader = vi.fn();
    send = send;
  });
  return send;
}

describe("import wizard", () => {
  beforeEach(() => {
    api.mockReset();
    toast.mockReset();
    refresh.mockReset();
    key.mockReset().mockReturnValueOnce("first").mockReturnValue("later");
  });
  afterEach(() => { vi.unstubAllGlobals(); });

  it.each([["en", en], ["fa", fa]] as const)("connects the file picker to its %s job requirement until a role is selected", (locale, messages) => {
    render(
      <NextIntlClientProvider locale={locale} messages={messages}>
        <ImportWizard zipLimit={200} />
      </NextIntlClientProvider>,
    );
    const file = screen.getByLabelText(messages.imports.file);
    expect(file).toBeDisabled();
    expect(file).toHaveAccessibleDescription(messages.imports.fileNeedsJob);
    expect(screen.getByText(messages.imports.fileNeedsJob)).toBeVisible();
    fireEvent.click(screen.getByText("Select role"));
    const enabled = screen.getByLabelText(messages.imports.file);
    expect(enabled).toBeEnabled();
    expect(enabled).not.toHaveAttribute("aria-describedby");
    expect(screen.queryByText(messages.imports.fileNeedsJob)).toBeNull();
  });

  it("never submits an old preview if a new selection fails or completes first", async () => {
    let finish: (value: unknown) => void = () => {};
    api.mockReturnValueOnce(new Promise((resolve) => { finish = resolve; }))
      .mockResolvedValueOnce(preview("Second"))
      .mockRejectedValueOnce(new Error("private response"));
    const { start, select } = show();
    select(sheet("First"));
    await waitFor(() => expect(api).toHaveBeenCalledOnce());
    select(sheet("Second"));
    expect(start).toBeDisabled();
    expect(await screen.findByText("Second")).toBeInTheDocument();
    await act(async () => finish(preview("First")));
    expect(screen.queryByText("First")).toBeNull();
    expect(start).toBeEnabled();
    select(sheet("Third"));
    expect(start).toBeDisabled();
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ description: en.imports.previewFailed })));
    expect(screen.queryByText("Second")).toBeNull();
    expect(start).toBeDisabled();
    expect(api.mock.calls.every(([, options]) => options.idempotent === false && options.body.preview)).toBe(true);
  });

  it("blocks repeated mappings and only retries the same reviewed submission", async () => {
    api.mockResolvedValueOnce(preview("Reviewed"))
      .mockRejectedValueOnce(new Error("private upstream body"))
      .mockResolvedValueOnce({ id: "imp_one" });
    const { start, select } = show();
    select(sheet("Reviewed"));
    const field = await screen.findByRole("combobox", { name: "Kadr field: email" });
    fireEvent.change(field, { target: { value: "name" } });
    expect(start).toBeDisabled();
    expect(screen.getByText(en.imports.duplicateMapping)).toBeInTheDocument();
    fireEvent.change(field, { target: { value: "email" } });
    fireEvent.click(start);
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ description: en.imports.startUnknown })));
    expect(JSON.stringify(toast.mock.calls)).not.toContain("private upstream");
    fireEvent.click(start);
    await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
    expect(key).toHaveBeenCalledOnce();
    expect(api.mock.calls[1]).toEqual(api.mock.calls[2]);
    expect(api.mock.calls[1]?.[1].headers).toEqual({ "Idempotency-Key": "first" });
    expect(start).toBeDisabled();
    expect(screen.queryByText("Reviewed")).toBeNull();
  });

  it("reuses the uploaded ZIP on a retry after a lost acknowledgement", async () => {
    const send = setUpload(201, JSON.stringify({ upload_id: "archive" }), "onload");
    api.mockRejectedValueOnce(new Error("timeout")).mockResolvedValueOnce({ id: "imp_two" });
    const { start, select } = show();
    fireEvent.click(screen.getByRole("radio", { name: /ZIP of résumés/ }));
    select(new File(["archive"], "file.zip"));
    fireEvent.click(start);
    await waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ description: en.imports.startUnknown })));
    fireEvent.click(start);
    await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
    expect(send).toHaveBeenCalledOnce();
    expect(api.mock.calls[0]).toEqual(api.mock.calls[1]);
    expect(api.mock.calls[0]?.[1].body.file_id).toBe("archive");
  });

  it.each([
    [5000, "2,000"], [200, "200"], [null,"2,000"],
  ] as const)("shows the effective ZIP cap before selecting a file on the %s tier", (limit, effective) => {
    show(limit);
    fireEvent.click(screen.getByRole("radio", { name: /ZIP of résumés/ }));
    expect(screen.getByText(/15 MiB/)).toHaveTextContent("up to " + effective + " files");
    if (limit === 5000) expect(screen.getByText(/15 MiB/)).toHaveTextContent("5,000");
  });

  it("blocks a ZIP beyond the upload ceiling without sending bytes and keeps CSV usable", () => {
    const send=setUpload(201, JSON.stringify({ upload_id: "archive" }), "onload");
    const { start, select }=show();
    fireEvent.click(screen.getByRole("radio", { name: /ZIP of résumés/ }));
    const big=new File(["data"],"big.zip");
    Object.defineProperty(big,"size",{value: 15*1024*1024+1});
    select(big);
    expect(start).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent(en.imports.splitFile);
    fireEvent.click(start);
    expect(send).not.toHaveBeenCalled();
    const exact=new File(["data"],"ok.zip");
    Object.defineProperty(exact,"size",{value: 15*1024*1024});
    select(exact);
    expect(start).toBeEnabled();
    fireEvent.click(screen.getByRole("radio", { name: /CSV/ }));
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("keeps CSV available when Core does not return a ZIP limit", () => {
    render(<NextIntlClientProvider locale="en" messages={en}><ImportWizard /></NextIntlClientProvider>);
    fireEvent.click(screen.getByText("Select role"));
    fireEvent.click(screen.getByRole("radio", { name: /ZIP of résumés/ }));
    expect(screen.getByRole("alert")).toHaveTextContent(en.imports.zipUnknown);
    expect(screen.getByLabelText(en.imports.file)).toBeDisabled();
    fireEvent.click(screen.getByRole("radio", { name: /CSV/ }));
    expect(screen.getByLabelText(en.imports.file)).toBeEnabled();
  });

  it("uses the lower configured ceiling and Persian numbers", () => {
    render(<NextIntlClientProvider locale="fa" messages={fa}><ImportWizard zipLimit={5000} intakeLimit={900} /></NextIntlClientProvider>);
    fireEvent.click(screen.getByText(fa.imports.zip));
    const status = screen.getByRole("status");
    expect(status).toHaveTextContent("۹۰۰");
    expect(status).toHaveTextContent("۵٬۰۰۰");
    expect(status).toHaveTextContent("۱۵");
  });

  it("does not send an archive for a disabled ZIP plan", () => {
    const { start, select }=show(0);
    fireEvent.click(screen.getByRole("radio", { name: /ZIP of résumés/ }));
    expect(screen.getByRole("alert")).toHaveTextContent(/not included/i);
    select(new File(["archive"],"file.zip"));
    expect(start).toBeDisabled();
    expect(api).not.toHaveBeenCalled();
  });

  it.each(["onload", "onabort", "ontimeout", "onerror"])("settles safely on malformed or interrupted upload %s", async (event) => {
    setUpload(201, "private response", event);
    const upload = uploadWithProgress(new File(["archive"], "file.zip"), vi.fn());
    await expect(upload).rejects.toMatchObject({ status: 201 });
    await expect(upload).rejects.not.toThrow("private response");
  });
});
