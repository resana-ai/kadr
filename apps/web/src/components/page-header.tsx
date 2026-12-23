import type { Device } from "@resana/ui/iso/devices";
import { PageArt } from "@resana/ui/page-art";
import type { ReactNode } from "react";
import { ChevronLeft } from "lucide-react";
import { RouteTile } from "@/components/shell/route-tile";
import { Link } from "@/i18n/navigation";

export function PageHeader({
  title,
  description,
  actions,
  crumbs,
  eyebrow,
  tile = true,
  device,
}: {
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
  crumbs?: { href: string; label: string }[];
  eyebrow?: ReactNode;
  tile?: boolean;
  device?: Device | false;
}) {
  return (
    <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {crumbs?.length ? (
          <nav aria-label="breadcrumb" className="mb-2">
            <ol className="flex flex-wrap items-center gap-1 text-sm text-muted">
              {crumbs.map((c) => (
                <li key={c.href} className="flex items-center gap-1">
                  <Link href={c.href} className="rounded-md px-1 hover:text-fg">
                    {c.label}
                  </Link>
                  <ChevronLeft className="size-3.5 ltr:rotate-180" aria-hidden />
                </li>
              ))}
            </ol>
          </nav>
        ) : null}
        <div className="flex items-center gap-4">
          {tile ? <PageArt title={title} description={description} device={device} otherwise={<RouteTile />} /> : null}
          <div className="min-w-0">
            {eyebrow ? <div className="mb-1">{eyebrow}</div> : null}
            <h1 className="text-balance text-2xl font-bold tracking-tight sm:text-3xl">{title}</h1>
            {description ? <p className="mt-1.5 max-w-3xl text-pretty text-muted">{description}</p> : null}
          </div>
        </div>
      </div>
      {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2 sm:flex-nowrap">{actions}</div> : null}
    </div>
  );
}
