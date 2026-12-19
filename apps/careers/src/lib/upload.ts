import "server-only";
import { send } from "./api";
import type { UploadTicket } from "./types";

export const MAX_RESUME_BYTES = 10 * 1024 * 1024;

export async function ticketFor(path: string, file: { name: string; type: string; size: number }): Promise<UploadTicket> {
  return send<UploadTicket>("POST", path, { name: file.name, content_type: file.type, size: file.size });
}

export async function putContent(url: string, body: BodyInit | ReadableStream<Uint8Array>, type: string, size?: number): Promise<void> {
  const res = await fetch(url, {
    method: "PUT",
    body,
    headers: { "Content-Type": type, ...(size ? { "Content-Length": String(size) } : {}) },
    cache: "no-store",
    duplex: "half",
  } as RequestInit & { duplex: "half" });
  if (!res.ok) throw new Error(`upload failed with ${res.status}`);
}

export async function uploadFile(path: string, file: File): Promise<UploadTicket> {
  const ticket = await ticketFor(path, { name: file.name, type: file.type || "application/octet-stream", size: file.size });
  await putContent(ticket.upload_url, Buffer.from(await file.arrayBuffer()), file.type || "application/octet-stream", file.size);
  return ticket;
}
