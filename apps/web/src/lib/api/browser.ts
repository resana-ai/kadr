"use client";

import { ApiError, toProblem } from "./problem";

export interface ApiOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  headers?: Record<string, string>;
  idempotent?: boolean;
  signal?: AbortSignal;
}

export function newIdempotencyKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export async function api<T>(path: string, options: ApiOptions = {}): Promise<T> {
  const method = options.method ?? (options.body === undefined ? "GET" : "POST");
  const headers: Record<string, string> = { Accept: "application/json", ...options.headers };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.idempotent ?? method === "POST") headers["Idempotency-Key"] ??= newIdempotencyKey();
  const res = await fetch(`/api/kadr${path}`, {
    method,
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
    credentials: "same-origin",
  });
  if (!res.ok) throw new ApiError(await toProblem(res));
  if (res.status === 204) return undefined as T;
  const etag = res.headers.get("etag");
  const data = (await res.json()) as T;
  if (etag && data && typeof data === "object") Object.defineProperty(data, "__etag", { value: etag, enumerable: false });
  return data;
}

export function etagOf(value: unknown): string | undefined {
  return value && typeof value === "object" ? ((value as { __etag?: string }).__etag ?? undefined) : undefined;
}

export async function apiAll<T>(path: string, maxPages = 10): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | null = null;
  for (let page = 0; page < maxPages; page += 1) {
    const separator = path.includes("?") ? "&" : "?";
    const res: { items: T[]; next_cursor?: string | null } = await api(cursor ? `${path}${separator}cursor=${encodeURIComponent(cursor)}` : path);
    items.push(...res.items);
    cursor = res.next_cursor ?? null;
    if (!cursor) break;
  }
  return items;
}
