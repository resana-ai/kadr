import { act, cleanup, fireEvent, renderHook } from "@testing-library/react";
import { StrictMode } from "react";
import { hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useResumeUpload } from "@/hooks/use-resume-upload";

const ticket = (id: string) => Response.json({ upload_id: id, put_url: `/api/uploads/${id}` });
const resume = (body: string) => new File([body], "resume.pdf", { type: "application/pdf" });
const request = vi.fn<typeof fetch>();

class Transfer {
  upload = {};
  status = 0;
  url = "";
  file?: File;
  onload?: () => void;
  onabort?: () => void;

  open(method: string, url: string) {
    expect(method).toBe("PUT");
    this.url = url;
  }

  setRequestHeader = vi.fn();

  send(file: File) {
    this.file = file;
    transfers.push(this);
  }

  abort = vi.fn(() => this.onabort?.());

  finish(status: number) {
    this.status = status;
    this.onload?.();
  }
}

const transfers: Transfer[] = [];

beforeEach(() => {
  transfers.length = 0;
  request.mockReset();
  vi.stubGlobal("fetch", request);
  vi.stubGlobal("XMLHttpRequest", Transfer);
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function Picker() {
  const { inputRef, state, upload, reset, retry } = useResumeUpload("job", "role-1");
  return (
    <form>
      <input
        ref={inputRef}
        type="file"
        name={state.status === "done" ? undefined : "resume"}
        onChange={(event) => {
          const file = event.currentTarget.files?.[0];
          if (file) void upload(file);
          else reset();
        }}
      />
      <output>{state.status === "done" ? state.uploadId : state.status}</output>
      <button type="button" onClick={retry}>Retry</button>
    </form>
  );
}

describe("résumé uploads", () => {
  it("adopts the native selection on hydration once even with a replayed change", async () => {
    request.mockResolvedValueOnce(ticket("one"));
    const form = <StrictMode><Picker /></StrictMode>;
    const host = document.createElement("div");
    host.innerHTML = renderToString(form);
    const input = host.querySelector("input")!;
    const file = resume("early");
    Object.defineProperty(input, "files", { value: [file] });
    expect(input.name).toBe("resume");
    expect(request).not.toHaveBeenCalled();

    const root = await act(() => hydrateRoot(host, form));
    try {
      expect(host.querySelector("output")).toHaveTextContent("uploading");
      fireEvent.change(input);
      expect(request).toHaveBeenCalledTimes(1);
      expect(request.mock.calls[0]?.[0]).toBe("/api/uploads");
      expect(JSON.parse(String(request.mock.calls[0]?.[1]?.body))).toEqual({
        scope: "job",
        id: "role-1",
        name: "resume.pdf",
        type: "application/pdf",
        size: file.size,
      });
      expect(transfers).toHaveLength(1);
      expect(transfers[0]?.file).toBe(file);
      await act(async () => transfers[0]!.finish(204));
      expect(host.querySelector("output")).toHaveTextContent("one");
      expect(input.name).toBe("");
      fireEvent.change(input);
      expect(request).toHaveBeenCalledTimes(1);
    } finally {
      await act(() => root.unmount());
    }
  });

  it("keeps a native file available on a malformed ticket and allows explicit retry", async () => {
    request.mockResolvedValueOnce(new Response("not JSON")).mockResolvedValueOnce(ticket("two"));
    const form = <Picker />;
    const host = document.createElement("div");
    host.innerHTML = renderToString(form);
    const input = host.querySelector("input")!;
    const root = await act(() => hydrateRoot(host, form));
    try {
      expect(request).not.toHaveBeenCalled();
      await act(async () => {
        fireEvent.change(input, { target: { files: [resume("retry")] } });
      });
      expect(host.querySelector("output")).toHaveTextContent("failed");
      expect(input.name).toBe("resume");
      expect(transfers).toHaveLength(0);
      await act(async () => {
        fireEvent.click(host.querySelector("button")!);
      });
      expect(request).toHaveBeenCalledTimes(2);
      expect(transfers).toHaveLength(1);
      await act(async () => transfers[0]!.finish(204));
      expect(host.querySelector("output")).toHaveTextContent("two");
    } finally {
      await act(() => root.unmount());
    }
  });

  it("never sends a late ticket after selecting a different file with the same metadata", async () => {
    let release!: (value: Response) => void;
    request.mockReturnValueOnce(new Promise<Response>((resolve) => {
      release = resolve;
    })).mockResolvedValueOnce(ticket("selected"));
    const { result } = renderHook(() => useResumeUpload("job", "role-1"));
    const selected = resume("new");
    await act(async () => {
      void result.current.upload(resume("old"));
      void result.current.upload(selected);
    });
    expect(request.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
    expect(transfers).toHaveLength(1);
    expect(transfers[0]?.file).toBe(selected);
    await act(async () => {
      transfers[0]!.finish(204);
      release(ticket("old"));
    });
    expect(transfers).toHaveLength(1);
    expect(result.current.state).toMatchObject({ status: "done", uploadId: "selected" });
  });

  it("aborts an active transfer on removal and ignores its late completion", async () => {
    request.mockResolvedValueOnce(ticket("cancelled"));
    const { result } = renderHook(() => useResumeUpload("job", "role-1"));
    await act(async () => {
      void result.current.upload(resume("old"));
    });
    await act(async () => {
      result.current.reset();
      transfers[0]!.finish(204);
    });
    expect(transfers[0]?.abort).toHaveBeenCalledTimes(1);
    expect(result.current.state.status).toBe("idle");
  });

  it("reports a rejected file without automatically retrying it", async () => {
    request.mockResolvedValueOnce(ticket("rejected"));
    const { result } = renderHook(() => useResumeUpload("job", "role-1"));
    await act(async () => {
      void result.current.upload(resume("rejected"));
    });
    await act(async () => transfers[0]!.finish(415));
    expect(result.current.state).toEqual({ status: "failed", code: "unsupported-file" });
    expect(transfers).toHaveLength(1);
  });

  it("does not resend an old file after its retry delay", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    request.mockResolvedValueOnce(ticket("old")).mockResolvedValueOnce(ticket("new"));
    const { result } = renderHook(() => useResumeUpload("job", "role-1"));
    await act(async () => {
      void result.current.upload(resume("old"));
    });
    await act(async () => transfers[0]!.finish(503));
    expect(result.current.state).toMatchObject({ status: "uploading", retrying: true });
    await act(async () => {
      void result.current.upload(resume("new"));
    });
    await act(async () => {
      transfers[1]!.finish(204);
      await vi.runAllTimersAsync();
    });
    expect(transfers.map((transfer) => transfer.url)).toEqual(["/api/uploads/old", "/api/uploads/new"]);
    expect(result.current.state).toMatchObject({ status: "done", uploadId: "new" });
  });

  it("stops immediately after the last allowed attempt on the same ticket", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    request.mockResolvedValueOnce(ticket("retry"));
    const { result } = renderHook(() => useResumeUpload("job", "role-1"));
    await act(async () => {
      void result.current.upload(resume("retry"));
    });
    for (const delay of [2000, 4000]) {
      await act(async () => {
        transfers.at(-1)!.finish(503);
        await vi.advanceTimersByTimeAsync(delay);
      });
    }
    await act(async () => transfers.at(-1)!.finish(503));
    expect(request).toHaveBeenCalledTimes(1);
    expect(transfers).toHaveLength(3);
    expect(result.current.state).toEqual({ status: "failed", code: "platform-unavailable" });
  });
});
