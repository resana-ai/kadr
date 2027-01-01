"use client";

import { useCallback, useRef, useState } from "react";

export type UploadState =
  | { status: "idle" }
  | { status: "uploading"; percent: number; retrying: boolean }
  | { status: "done"; uploadId: string; name: string; type: string; size: number }
  | { status: "failed"; code: string };

const ATTEMPTS = 3;

function putWithProgress(url: string, file: File, signal: AbortSignal, onProgress: (percent: number) => void): Promise<number> {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    const abort = () => xhr.abort();
    const finish = (status: number) => {
      signal.removeEventListener("abort", abort);
      resolve(status);
    };
    xhr.open("PUT", url);
    xhr.setRequestHeader("Content-Type", file.type || "application/octet-stream");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && event.total > 0) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onload = () => finish(xhr.status);
    xhr.onerror = xhr.ontimeout = xhr.onabort = () => finish(0);
    xhr.timeout = 120_000;
    signal.addEventListener("abort", abort, { once: true });
    xhr.send(file);
  });
}

export function useResumeUpload(scope: "job" | "portal", id: string) {
  const [state, setState] = useState<UploadState>({ status: "idle" });
  const input = useRef<HTMLInputElement | null>(null);
  const active = useRef<{ file: File; controller: AbortController } | null>(null);

  const stop = useCallback(() => {
    active.current?.controller.abort();
    active.current = null;
  }, []);

  const upload = useCallback(
    async (file: File) => {
      if (active.current?.file === file) return;
      stop();
      const controller = new AbortController();
      active.current = { file, controller };
      const { signal } = controller;
      const type = file.type || "application/octet-stream";
      setState({ status: "uploading", percent: 0, retrying: false });
      try {
        const response = await fetch("/api/uploads", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ scope, id, name: file.name, type, size: file.size }),
          signal,
        });
        if (signal.aborted) return;
        const ticket: { upload_id?: string; put_url?: string; code?: string } | null = await response.json();
        if (signal.aborted) return;
        if (!response.ok || typeof ticket?.upload_id !== "string" || !ticket.upload_id || typeof ticket.put_url !== "string" || !ticket.put_url) {
          setState({ status: "failed", code: typeof ticket?.code === "string" ? ticket.code : "platform-unavailable" });
          return;
        }
        for (let attempt = 1; attempt <= ATTEMPTS; attempt += 1) {
          if (signal.aborted) return;
          const status = await putWithProgress(ticket.put_url, file, signal, (percent) => {
            if (!signal.aborted) setState({ status: "uploading", percent, retrying: attempt > 1 });
          });
          if (signal.aborted) return;
          if (status >= 200 && status < 300) {
            setState({ status: "done", uploadId: ticket.upload_id, name: file.name, type, size: file.size });
            return;
          }
          if (status === 415) {
            setState({ status: "failed", code: "unsupported-file" });
            return;
          }
          if ((status >= 400 && status < 500) || attempt === ATTEMPTS) break;
          setState({ status: "uploading", percent: 0, retrying: true });
          await new Promise((resolve) => setTimeout(resolve, 1000 * 2 ** attempt));
        }
      } catch {
        if (signal.aborted) return;
      }
      setState({ status: "failed", code: "platform-unavailable" });
    },
    [scope, id, stop],
  );

  const inputRef = useCallback(
    (node: HTMLInputElement | null) => {
      if (!node) return;
      input.current = node;
      queueMicrotask(() => {
        const file = node.files?.[0];
        if (input.current === node && file) void upload(file);
      });
      return () => {
        input.current = null;
        stop();
      };
    },
    [stop, upload],
  );

  const reset = useCallback(() => {
    stop();
    if (input.current) {
      input.current.value = "";
      input.current.focus();
    }
    setState({ status: "idle" });
  }, [stop]);

  const retry = useCallback(() => {
    const file = input.current?.files?.[0];
    if (!file) {
      reset();
      return;
    }
    stop();
    void upload(file);
  }, [reset, stop, upload]);

  return { state, inputRef, upload, reset, retry };
}
