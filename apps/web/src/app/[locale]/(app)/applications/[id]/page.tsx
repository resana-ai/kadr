import { getLocale } from "next-intl/server";
import { redirect } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import type { Application } from "@/lib/types";

export default async function ApplicationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const app = await apiGet<Application>(`/v1/applications/${encodeURIComponent(id)}`);
  redirect({ href: `/jobs/${app.job_id}/pipeline?app=${app.id}`, locale: await getLocale() });
}
