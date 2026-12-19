import "server-only";
import { notFound } from "next/navigation";
import { cache } from "react";
import { maybe, read, siteTag } from "./api";
import type { JobList, PublicJob, Site } from "./types";

export const loadSite = cache(async (slug: string, preview?: string): Promise<Site> => {
  const query = preview ? `?preview=${encodeURIComponent(preview)}` : "";
  const site = await maybe(read<Site>(`/sites/${encodeURIComponent(slug)}${query}`, { tags: [siteTag(slug)], revalidate: preview ? 0 : undefined }));
  if (!site) notFound();
  return site;
});

export const loadJobs = cache(async (slug: string, filters: Record<string, string> = {}): Promise<JobList> => {
  const query = new URLSearchParams(Object.entries(filters).filter(([, value]) => value)).toString();
  return read<JobList>(`/sites/${encodeURIComponent(slug)}/jobs${query ? `?${query}` : ""}`, { tags: [siteTag(slug)] });
});

export const loadJob = cache(async (slug: string, jobSlug: string): Promise<PublicJob> => {
  const job = await maybe(read<PublicJob>(`/sites/${encodeURIComponent(slug)}/jobs/${encodeURIComponent(jobSlug)}`, { tags: [siteTag(slug)] }));
  if (!job) notFound();
  return job;
});
