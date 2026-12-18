import { revalidateTag } from "next/cache";
import type { NextRequest } from "next/server";
import { verifySignature } from "@/lib/upload-token";

export async function POST(request: NextRequest) {
  const body = await request.text();
  if (!verifySignature(request.headers.get("kadr-signature"), body)) {
    return Response.json({ revalidated: false }, { status: 401 });
  }
  let tags: unknown;
  try {
    tags = (JSON.parse(body) as { tags?: unknown }).tags;
  } catch {
    return Response.json({ revalidated: false }, { status: 400 });
  }
  const valid = Array.isArray(tags)
    ? tags.filter((tag): tag is string => typeof tag === "string" && /^(site|host):[\w.-]{1,200}$/.test(tag))
    : [];
  for (const tag of valid) revalidateTag(tag, "max");
  return Response.json({ revalidated: valid });
}
