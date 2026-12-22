import { PanelHeader } from "@/components/hiring-scene";
import { Badge } from "@resana/ui/badge";
import { Avatar, EmptyState } from "@resana/ui/feedback";
import { formatNumber } from "@resana/ui/jalali";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { DuplicateActions } from "@/components/candidates/duplicate-actions";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";

interface Person {
  id: string;
  name: string;
  city: string | null;
  headline: string | null;
}

interface Suggestion {
  id: string;
  signals: string[];
  confidence: number;
  a: Person;
  b: Person;
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "duplicates" });
  return { title: t("title") };
}

function PersonCard({ person, label }: { person: Person; label: string }) {
  return (
    <Link href={`/candidates/${person.id}`} aria-label={`${label}: ${person.name}`} className="flex min-w-0 flex-1 items-center gap-3 rounded-xl border border-line p-3 transition-colors hover:bg-fg/[0.02]">
      <Avatar name={person.name} size={40} />
      <span className="min-w-0">
        <span className="block truncate font-bold">{person.name}</span>
        <span className="block truncate text-sm text-muted">{[person.headline, person.city].filter(Boolean).join(" · ")}</span>
      </span>
    </Link>
  );
}

export default async function DuplicatesPage() {
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("duplicates");
  const nav = await getTranslations("nav");
  const data = await apiGet<{ items: Suggestion[] }>("/v1/duplicates");
  return (
    <div className="mx-auto max-w-5xl">
      <PanelHeader compact initial={1}>
        <PageHeader tile={false} crumbs={[{ href: "/candidates", label: nav("candidates") }]} title={t("title")} description={t("description")} />
      </PanelHeader>
      {data.items.length === 0 ? (
        <div className="surface-card">
          <EmptyState art="people" title={t("empty")} />
        </div>
      ) : (
        <ul className="flex flex-col gap-4">
          {data.items.map((s) => (
            <li key={s.id} className="surface-card flex flex-col gap-4 p-5">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="violet">{t("confidence", { value: formatNumber(Math.round(s.confidence * 100), locale) })}</Badge>
                {s.signals.map((signal) => (
                  <Badge key={signal} tone="neutral">
                    {t.has(`signals.${signal}`) ? t(`signals.${signal}`) : signal}
                  </Badge>
                ))}
              </div>
              <div className="flex flex-col gap-3 sm:flex-row">
                <PersonCard person={s.a} label="1" />
                <PersonCard person={s.b} label="2" />
              </div>
              <DuplicateActions suggestionId={s.id} a={s.a.id} b={s.b.id} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
