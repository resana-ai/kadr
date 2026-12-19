import type { Uploaded } from "../shared/messages";
import type { Applicant } from "../shared/types";
import { ask } from "./bus";

const TYPES = new Set([
  "application/pdf",
  "application/msword",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "application/rtf",
  "text/rtf",
  "text/plain",
  "image/jpeg",
  "image/png",
  "image/webp",
]);
const MAX_BYTES = 10 * 1024 * 1024;
export const RESUME_LIMIT = 20;

function base64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let index = 0; index < bytes.length; index += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(index, index + 0x8000));
  }
  return btoa(binary);
}

function named(response: Response, url: URL): string {
  const header = response.headers.get("content-disposition") ?? "";
  const found = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(header)?.[1];
  if (found) {
    try {
      return decodeURIComponent(found).slice(0, 200);
    } catch {
      return found.slice(0, 200);
    }
  }
  const last = url.pathname.split("/").filter(Boolean).pop() ?? "";
  return /\.[a-z0-9]{2,5}$/i.test(last) ? last.slice(0, 200) : "resume";
}

async function fetchHere(url: URL): Promise<{ data: string; name: string; content_type: string } | null> {
  const response = await fetch(url.href, { credentials: "include", cache: "no-store" });
  if (!response.ok) return null;
  const type = (response.headers.get("content-type") ?? "").split(";")[0]?.trim().toLowerCase() ?? "";
  if (!TYPES.has(type)) return null;
  const buffer = await response.arrayBuffer();
  if (!buffer.byteLength || buffer.byteLength > MAX_BYTES) return null;
  return { data: base64(buffer), name: named(response, url), content_type: type };
}

export async function attachResumes(people: Applicant[], product: string, limit = RESUME_LIMIT): Promise<number> {
  let attached = 0;
  for (const person of people) {
    if (attached >= limit) break;
    if (!person.resume_url || person.resume_file_id) continue;
    try {
      const url = new URL(person.resume_url, location.href);
      if (url.protocol !== "https:") continue;
      const local = url.origin === location.origin ? await fetchHere(url) : null;
      if (url.origin === location.origin && !local) continue;
      const answer = await ask<Uploaded>(
        local ? { type: "upload", product, ...local } : { type: "upload", product, name: "resume", content_type: "", url: url.href },
      );
      person.resume_file_id = answer.file_id;
      person.resume_name = answer.name;
      person.resume_type = answer.content_type;
      attached += 1;
    } catch {
      continue;
    }
  }
  return attached;
}
