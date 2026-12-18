import { env } from "@/lib/env";

export function GET(request: Request) {
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  const origin = host && !env.primaryHosts.includes(host.toLowerCase()) ? `https://${host}` : env.publicUrl;
  const body = ["User-agent: *", "Allow: /", "Disallow: /p/", "Disallow: /fa/p/", "Disallow: /api/", `Sitemap: ${origin}/sitemap.xml`, ""].join("\n");
  return new Response(body, { headers: { "Content-Type": "text/plain; charset=utf-8" } });
}
