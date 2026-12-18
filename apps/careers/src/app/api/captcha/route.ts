import { readFresh } from "@/lib/api";
import type { WorkChallenge } from "@/lib/types";

export async function GET() {
  try {
    const challenge = await readFresh<WorkChallenge>("/captcha?mode=work");
    return Response.json(challenge, { headers: { "Cache-Control": "no-store" } });
  } catch {
    return Response.json({ code: "platform-unavailable" }, { status: 503 });
  }
}
