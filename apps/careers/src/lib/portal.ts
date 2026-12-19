import "server-only";
import { cache } from "react";
import { ApiError, readFresh } from "./api";
import type { PortalStatus } from "./types";

export type PortalLoad = { ok: true; status: PortalStatus } | { ok: false; reason: "expired" | "missing" };

export const loadPortal = cache(async (token: string): Promise<PortalLoad> => {
  if (!/^[\w-]{10,80}$/.test(token)) return { ok: false, reason: "missing" };
  try {
    return { ok: true, status: await readFresh<PortalStatus>(`/applications/${token}`) };
  } catch (error) {
    if (error instanceof ApiError && error.status === 410) return { ok: false, reason: "expired" };
    if (error instanceof ApiError && (error.status === 404 || error.status === 401 || error.status === 403)) return { ok: false, reason: "missing" };
    throw error;
  }
});

export function flash(query: Record<string, string | string[] | undefined>): { done: string | null; error: string | null } {
  const one = (value: string | string[] | undefined) => (typeof value === "string" ? value.slice(0, 40) : null);
  return { done: one(query.done), error: one(query.error) };
}
