import { PanelHeader } from "@/components/hiring-scene";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { CareersBuilder } from "@/components/careers/builder";
import { PageHeader } from "@/components/page-header";
import { apiGet } from "@/lib/api/server";
import { env } from "@/lib/env";
import type { CareersSiteView, Me } from "@/lib/types";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "careersBuilder" });
  return { title: t("title") };
}

export default async function CareersBuilderPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "careersBuilder" });
  const [site, me] = await Promise.all([apiGet<CareersSiteView>("/v1/careers-site"), apiGet<Me>("/v1/me")]);
  const canPublish = (me.capabilities["careers.publish"] ?? "none") !== "none";
  return (
    <div className="mx-auto max-w-7xl">
      <PanelHeader compact initial={0} review="channel_review">
        <PageHeader tile={false} title={t("title")} description={t("description")} />
      </PanelHeader>
      <CareersBuilder initial={site} careersUrl={env.careersUrl} canPublish={canPublish} />
    </div>
  );
}
