import type { NextRequest } from "next/server";
import { ApiError } from "@/lib/api";
import { MAX_RESUME_BYTES, ticketFor } from "@/lib/upload";
import { sealUploadUrl } from "@/lib/upload-token";

interface UploadRequest {
  scope?: "job" | "portal";
  id?: string;
  name?: string;
  type?: string;
  size?: number;
}

export async function POST(request: NextRequest) {
  const body = (await request.json().catch(() => ({}))) as UploadRequest;
  const id = String(body.id ?? "");
  const size = Number(body.size ?? 0);
  if (!/^[\w-]{4,80}$/.test(id) || !body.name || !body.type || size <= 0 || size > MAX_RESUME_BYTES) {
    return Response.json({ code: "unsupported-file" }, { status: 415 });
  }
  const path = body.scope === "portal" ? `/applications/${id}/uploads` : `/jobs/${id}/uploads`;
  try {
    const ticket = await ticketFor(path, { name: body.name.slice(0, 200), type: body.type, size });
    return Response.json({
      upload_id: ticket.upload_id,
      put_url: `/api/uploads/${sealUploadUrl(ticket.upload_url)}`,
    });
  } catch (error) {
    if (error instanceof ApiError) {
      return Response.json({ code: error.code || "platform-unavailable" }, { status: error.status });
    }
    return Response.json({ code: "platform-unavailable" }, { status: 503 });
  }
}
