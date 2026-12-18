import "server-only";
import { headers } from "next/headers";
import { env } from "./env";
import type { Problem } from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly problem: Problem;

  constructor(status: number, problem: Problem) {
    super(problem.detail ?? problem.title ?? `API error ${status}`);
    this.status = status;
    this.problem = problem;
  }

  get code(): string {
    return (this.problem.code ?? "").replace(/^KADR_/, "").toLowerCase();
  }
}

export interface ReadOptions {
  tags?: string[];
  revalidate?: number;
}

async function parse<T>(res: Response): Promise<T> {
  const text = await res.text();
  const body = text ? (JSON.parse(text) as unknown) : null;
  if (!res.ok) {
    const problem = (body && typeof body === "object" ? body : {}) as Problem;
    throw new ApiError(res.status, { ...problem, status: res.status });
  }
  return body as T;
}

export async function read<T>(path: string, options: ReadOptions = {}): Promise<T> {
  const res = await fetch(`${env.apiUrl}/v1/public${path}`, {
    headers: { Accept: "application/json" },
    next: { revalidate: options.revalidate ?? env.revalidateSeconds, tags: options.tags ?? [] },
  });
  return parse<T>(res);
}

export async function readFresh<T>(path: string): Promise<T> {
  const res = await fetch(`${env.apiUrl}/v1/public${path}`, {
    headers: { Accept: "application/json", ...(await forwarded()) },
    cache: "no-store",
  });
  return parse<T>(res);
}

export async function send<T>(method: "POST" | "PATCH", path: string, body: unknown = {}): Promise<T> {
  const res = await fetch(`${env.apiUrl}/v1/public${path}`, {
    method,
    headers: { "Content-Type": "application/json", Accept: "application/json", ...(await forwarded()) },
    body: JSON.stringify(body),
    cache: "no-store",
  });
  return parse<T>(res);
}

export async function forwarded(): Promise<Record<string, string>> {
  const incoming = await headers();
  const chain = incoming.get("x-forwarded-for")?.trim();
  const real = incoming.get("x-real-ip")?.trim();
  const value = chain || real || "";
  return value ? { "X-Forwarded-For": value } : {};
}

export async function maybe<T>(promise: Promise<T>): Promise<T | null> {
  try {
    return await promise;
  } catch (error) {
    if (error instanceof ApiError && (error.status === 404 || error.status === 410)) return null;
    throw error;
  }
}

export function siteTag(slug: string): string {
  return `site:${slug}`;
}
