import { copilotEndpoint } from "@/lib/copilot-launcher";
import { Skeleton } from "@resana/ui/feedback";
import { connection } from "next/server";
import { setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { MeProvider } from "@/components/me-context";
import { CompanyTheme } from "@/components/company-theme";
import { AppFrame } from "@/components/shell/app-frame";
import { apiGet, apiTry } from "@/lib/api/server";
import { copilotUrl } from "@/lib/copilot";
import { readSession } from "@/lib/session";
import type { Me } from "@/lib/types";
import { env } from "@/lib/env";

async function Shell({ children }: { children: ReactNode }) {
  await connection();
  const [me, approvals, session] = await Promise.all([
    apiGet<Me>("/v1/me"),
    apiTry<{ approvals: unknown[]; drafts: unknown[] }>("/v1/approvals"),
    readSession(),
  ]);
  const info = session.token
    ? await fetch(`${env.platformUrl}/oauth/userinfo`, {
        headers: { Authorization: `Bearer ${session.token}` },
        cache: "no-store",
      })
        .then((r) =>
          r.ok
            ? (r.json() as Promise<{ orgs: { id: string; name: string; role: string }[] }>)
            : { orgs: [] },
        )
        .catch(() => ({ orgs: [] }))
    : { orgs: [] };
  const waiting = (approvals?.approvals.length ?? 0) + (approvals?.drafts.length ?? 0);
  return (
    <MeProvider me={me}>
      <CompanyTheme orgId={me.org.id} kind="kadr" />
      <AppFrame
        orgs={info.orgs}
        approvals={waiting}
        canCreateJob={(me.capabilities["job.create_draft"] ?? "none") !== "none"}
        copilotUrl={copilotUrl()}
        reviewBase={copilotEndpoint(process.env.RESANA_HIRE_COPILOT_URL) ?? null}
      >
        {children}
      </AppFrame>
    </MeProvider>
  );
}

function ShellSkeleton() {
  return (
    <div className="app-frame flex min-h-dvh lg:h-dvh lg:overflow-hidden">
      <div className="hidden w-[15.5rem] shrink-0 lg:block" />
      <div className="flex min-w-0 flex-1 flex-col lg:py-2 lg:pe-2">
        <div className="app-sheet flex-1 lg:rounded-2xl">
          <div className="h-14 border-b border-line" />
          <div className="space-y-4 p-8">
            <Skeleton className="h-8 w-64" />
            <Skeleton className="h-40 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        </div>
      </div>
    </div>
  );
}

export default async function AppLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <Suspense fallback={<ShellSkeleton />}>
      <Shell>{children}</Shell>
    </Suspense>
  );
}
