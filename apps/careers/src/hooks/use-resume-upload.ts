"use client";

import { useCallback, useRef, useState } from "react";

export type UploadState =
  | { status: "idle" }
  | { status: "uploading"; percent: number; retrying: boolean }
  | { status: "done"; uploadId: string; name: string; type: string; size: number }
  | { status: "failed"; code: string };

const ATTEMPTS = 3;

function putWithProgress(url: string, file: File, onProgress: (percent: number) => void): Promise<number> {
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open("PUT", url);
    xhr.setRequestHeader("Content-Type", file.type || "application/octet-stream");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(Math.round((event.loaded / event.total) * 100));
    };
    xhr.onload = () => resolve(xhr.status);
    xhr.onerror = () => resolve(0);
    xhr.ontimeout = () => resolve(0);
    xhr.timeout = 120_000;
    xhr.send(file);
  });
}

export function useResumeUpload(scope: "job" | "portal", id: string) {
  const [state, setState] = useState<UploadState>({ status: "idle" });
  const generation = useRef(0);

  const upload = useCallback(
    async (file: File) => {
      const current = ++generation.current;
      setState({ status: "uploading", percent: 0, retrying: false });
      const type = file.type || "application/octet-stream";
      const ticketRes = await fetch("/api/uploads", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ scope, id, name: file.name, type, size: file.size }),
      }).catch(() => null);
      if (!ticketRes?.ok) {
        const body = (await ticketRes?.json().catch(() => ({}))) as { code?: string } | undefined;
        if (current === generation.current) setState({ status: "failed", code: body?.code ?? "platform-unavailable" });
        return;
      }
      const ticket = (await ticketRes.json()) as { upload_id: string; put_url: string };
      for (let attempt = 1; attempt <= ATTEMPTS; attempt += 1) {
        const status = await putWithProgress(ticket.put_url, file, (percent) => {
          if (current === generation.current) setState({ status: "uploading", percent, retrying: attempt > 1 });
        });
        if (current !== generation.current) return;
        if (status >= 200 && status < 300) {
          setState({ status: "done", uploadId: ticket.upload_id, name: file.name, type, size: file.size });
          return;
        }
        if (status >= 400 && status < 500) break;
        setState({ status: "uploading", percent: 0, retrying: true });
        await new Promise((resolve) => setTimeout(resolve, 1000 * 2 ** attempt));
      }
      setState({ status: "failed", code: "platform-unavailable" });
    },
    [scope, id],
  );

  const reset = useCallback(() => {
    generation.current += 1;
    setState({ status: "idle" });
  }, []);

  return { state, upload, reset };
}
