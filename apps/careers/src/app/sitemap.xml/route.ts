import { read, siteTag } from "@/lib/api";
import { env } from "@/lib/env";
import type { JobList } from "@/lib/types";

interface SiteRow {
  slug: string;
  custom_domain: string | null;
  updated_at: string;
}

function escape(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function entry(en: string, fa: string, modified?: string | null): string {
  const lastmod = modified ? `<lastmod>${escape(new Date(modified).toISOString())}</lastmod>` : "";
  const alternates =
    `<xhtml:link rel="alternate" hreflang="en" href="${escape(en)}"/>` +
    `<xhtml:link rel="alternate" hreflang="fa" href="${escape(fa)}"/>` +
    `<xhtml:link rel="alternate" hreflang="x-default" href="${escape(en)}"/>`;
  return `<url><loc>${escape(en)}</loc>${lastmod}${alternates}</url><url><loc>${escape(fa)}</loc>${lastmod}${alternates}</url>`;
}

export async function GET(request: Request) {
  const host = (request.headers.get("x-forwarded-host") ?? request.headers.get("host") ?? "").toLowerCase();
  const sites = (await read<{ items: SiteRow[] }>("/sites", { tags: ["sites"] })).items;
  const own = sites.find((site) => site.custom_domain && site.custom_domain === host.replace(/:\d+$/, ""));
  const scope = own ? [own] : sites;
  const urls: string[] = [];
  for (const site of scope) {
    const base = own ? `https://${own.custom_domain}` : `${env.publicUrl}/c/${site.slug}`;
    const faBase = own ? `https://${own.custom_domain}/fa` : `${env.publicUrl}/fa/c/${site.slug}`;
    urls.push(entry(base, faBase, site.updated_at));
    const jobs = await read<JobList>(`/sites/${site.slug}/jobs`, { tags: [siteTag(site.slug)] });
    for (const job of jobs.items) {
      urls.push(entry(`${base}/jobs/${job.slug}`, `${faBase}/jobs/${job.slug}`, job.published_at));
    }
  }
  const xml = `<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">${urls.join("")}</urlset>`;
  return new Response(xml, { headers: { "Content-Type": "application/xml; charset=utf-8" } });
}
