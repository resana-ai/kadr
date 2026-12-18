"use client";

import { useEffect, useState } from "react";

export type WorkState = { status: "working" } | { status: "solved"; solution: string } | { status: "unavailable" };

export function useProofOfWork(): WorkState {
  const [state, setState] = useState<WorkState>({ status: "working" });
  useEffect(() => {
    let worker: Worker | null = null;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch("/api/captcha", { cache: "no-store" });
        if (!res.ok) throw new Error("captcha unavailable");
        const challenge = (await res.json()) as { token: string; difficulty: number };
        worker = new Worker(new URL("../workers/pow.worker.ts", import.meta.url), { type: "module" });
        worker.onmessage = (event: MessageEvent<{ token: string; counter: string | null }>) => {
          if (cancelled) return;
          setState(
            event.data.counter === null
              ? { status: "unavailable" }
              : { status: "solved", solution: `${event.data.token}:${event.data.counter}` },
          );
          worker?.terminate();
        };
        worker.onerror = () => {
          if (!cancelled) setState({ status: "unavailable" });
        };
        worker.postMessage(challenge);
      } catch {
        if (!cancelled) setState({ status: "unavailable" });
      }
    })();
    return () => {
      cancelled = true;
      worker?.terminate();
    };
  }, []);
  return state;
}
