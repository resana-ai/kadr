import type { NextRequest } from "next/server";
import { MAX_RESUME_BYTES, putContent } from "@/lib/upload";
import { openUploadUrl } from "@/lib/upload-token";

export async function PUT(request: NextRequest, { params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  const target = openUploadUrl(token);
  if (!target) return Response.json({ code: "forbidden" }, { status: 403 });
  const size = Number(request.headers.get("content-length") ?? 0);
  if (!request.body || size <= 0 || size > MAX_RESUME_BYTES) {
    return Response.json({ code: "unsupported-file" }, { status: 415 });
  }
  try {
    await putContent(target, request.body, request.headers.get("content-type") ?? "application/octet-stream", size);
  } catch {
    return Response.json({ code: "platform-unavailable" }, { status: 502 });
  }
  return new Response(null, { status: 204 });
}
