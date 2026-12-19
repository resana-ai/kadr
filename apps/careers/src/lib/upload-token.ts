import "server-only";
import { createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { env } from "./env";

const secret = process.env.CAREERS_SECRET || env.revalidateSecret || randomBytes(32).toString("hex");

function mac(value: string): string {
  return createHmac("sha256", secret).update(value).digest("base64url");
}

export function sealUploadUrl(url: string): string {
  const payload = Buffer.from(url).toString("base64url");
  return `${payload}.${mac(payload)}`;
}

export function openUploadUrl(token: string): string | null {
  const [payload, signature] = token.split(".");
  if (!payload || !signature) return null;
  const expected = Buffer.from(mac(payload));
  const given = Buffer.from(signature);
  if (expected.length !== given.length || !timingSafeEqual(expected, given)) return null;
  const url = Buffer.from(payload, "base64url").toString();
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  return env.uploadOrigins.includes(parsed.origin.toLowerCase()) ? url : null;
}

export function verifySignature(header: string | null, body: string, now = Date.now()): boolean {
  if (!env.revalidateSecret || !header) return false;
  const parts = Object.fromEntries(header.split(",").map((part) => part.split("=") as [string, string]));
  const timestamp = Number(parts.t);
  if (!Number.isFinite(timestamp) || Math.abs(now / 1000 - timestamp) > 300 || !parts.v1) return false;
  const expected = Buffer.from(createHmac("sha256", env.revalidateSecret).update(`${timestamp}.${body}`).digest("hex"));
  const given = Buffer.from(parts.v1);
  return expected.length === given.length && timingSafeEqual(expected, given);
}
