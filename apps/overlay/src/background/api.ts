import type { Failure } from "../shared/messages";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
  }
}

export function cleanCore(input: string): string | null {
  try {
    const url = new URL(input.trim());
    if (url.protocol !== "https:" && !(url.protocol === "http:" && /^(localhost|127\.0\.0\.1|[a-z0-9.-]+\.localhost)$/.test(url.hostname))) {
      return null;
    }
    return url.origin;
  } catch {
    return null;
  }
}

export async function request<T>(core: string, token: string | null, path: string, init: { method?: string; body?: unknown; etag?: string } = {}): Promise<{ status: number; data: T | null; etag: string | null }> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (init.etag) headers["If-None-Match"] = init.etag;
  let response: Response;
  try {
    response = await fetch(`${core}/platform/v1/companion${path}`, {
      method: init.method ?? (init.body === undefined ? "GET" : "POST"),
      headers,
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      credentials: "omit",
      cache: "no-store",
    });
  } catch {
    throw new ApiError("Resana could not be reached", 0, "unreachable");
  }
  if (response.status === 304 || response.status === 204) return { status: response.status, data: null, etag: response.headers.get("etag") };
  let data: unknown = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const problem = (data ?? {}) as { detail?: string; title?: string; code?: string };
    throw new ApiError(problem.detail || problem.title || `Resana answered ${response.status}`, response.status, problem.code);
  }
  return { status: response.status, data: data as T, etag: response.headers.get("etag") };
}

export function failure(error: unknown): Failure {
  if (error instanceof ApiError) return { error: error.message, status: error.status, code: error.code };
  return { error: error instanceof Error ? error.message : "Something went wrong" };
}
