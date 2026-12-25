import "server-only";
import { notFound } from "next/navigation";
import createClient from "openapi-fetch";
import { env } from "../env";
import { getLocale } from "next-intl/server";
import { readSession } from "../session";
import { ApiError, toProblem } from "./problem";
import type { paths } from "./schema";

async function headers(): Promise<Record<string, string>> {
  const { token, org } = await readSession();
  return {
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(org ? { "X-Resana-Org": org } : {}),
    "Accept-Language": await getLocale().catch(() => "en"),
  };
}

export async function kadr() {
  return createClient<paths>({ baseUrl: env.apiUrl, headers: await headers() });
}

export async function apiGet<T>(
  path: string,
  { allow404 = false, concealForbidden = false }: { allow404?: boolean; concealForbidden?: boolean } = {},
): Promise<T> {
  const res = await fetch(`${env.apiUrl}${path}`, { headers: await headers(), cache: "no-store" });
  if ((res.status === 404 && !allow404) || (res.status === 403 && concealForbidden)) notFound();
  if (!res.ok) throw new ApiError(await toProblem(res));
  return (await res.json()) as T;
}

export async function apiTry<T>(path: string): Promise<T | null> {
  try {
    return await apiGet<T>(path, { allow404: true });
  } catch {
    return null;
  }
}

export async function platformGet<T>(path: string): Promise<T | null> {
  const res = await fetch(`${env.platformUrl}/platform/v1${path}`, { headers: await headers(), cache: "no-store" }).catch(
    () => null,
  );
  if (!res?.ok) return null;
  return (await res.json()) as T;
}

export async function apiGetAll<T>(path: string, maxPages = 10): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | null = null;
  for (let page = 0; page < maxPages; page += 1) {
    const separator = path.includes("?") ? "&" : "?";
    const res: { items: T[]; next_cursor?: string | null } = await apiGet(cursor ? `${path}${separator}cursor=${encodeURIComponent(cursor)}` : path);
    items.push(...res.items);
    cursor = res.next_cursor ?? null;
    if (!cursor) break;
  }
  return items;
}
