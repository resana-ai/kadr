import { env } from "@/lib/env";

export async function GET(_request: Request, { params }: { params: Promise<{ token: string; id: string }> }) {
  const { token, id } = await params;
  if (!/^[\w-]{10,80}$/.test(token) || !/^[\w-]{4,80}$/.test(id)) return new Response(null, { status: 404 });
  const res = await fetch(
    `${env.apiUrl}/v1/public/applications/${encodeURIComponent(token)}/interviews/${encodeURIComponent(id)}.ics`,
    { cache: "no-store" },
  );
  if (!res.ok) return new Response(null, { status: res.status });
  return new Response(await res.text(), {
    headers: {
      "Content-Type": "text/calendar; charset=utf-8",
      "Content-Disposition": 'attachment; filename="interview.ics"',
      "Cache-Control": "private, no-store",
      "Referrer-Policy": "no-referrer",
    },
  });
}
