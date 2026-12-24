"use client";

import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Input } from "@resana/ui/input";
import { Building2, MapPin, Plus, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useSave } from "./use-save";

interface Department {
  id: string;
  name: string;
}
interface Location {
  id: string;
  name: string;
  city: string;
  address: string | null;
  map_url: string | null;
}

export function StructureSettings({ departments, locations, canEdit }: { departments: Department[]; locations: Location[]; canEdit: boolean }) {
  const t = useTranslations("settings.structure");
  const router = useRouter();
  const { busy, run } = useSave();
  const [dep, setDep] = useState("");
  const [loc, setLoc] = useState({ name: "", city: "", address: "", map_url: "" });

  async function call(path: string, method: "POST" | "DELETE", body?: unknown) {
    const ok = await run(() => api(path, { method, body }));
    if (ok !== null) router.refresh();
    return ok !== null;
  }

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader title={t("departments")} icon={<Building2 className="size-4" strokeWidth={1.75} />} />
        <CardBody className="flex flex-col gap-3">
          {departments.length === 0 ? <p className="text-sm text-muted">{t("empty")}</p> : null}
          <ul className="flex flex-wrap gap-2">
            {departments.map((d) => (
              <li key={d.id} className="flex items-center gap-1 rounded-full border border-line py-1 ps-3 pe-1 text-sm">
                {d.name}
                {canEdit ? (
                  <Button variant="ghost" size="sm" aria-label={`${t("remove")} ${d.name}`} onClick={() => call(`/v1/departments/${d.id}`, "DELETE")}>
                    <Trash2 className="size-3.5" strokeWidth={1.75} aria-hidden />
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
          {canEdit ? (
            <form
              className="flex gap-2"
              onSubmit={async (e) => {
                e.preventDefault();
                if (await call("/v1/departments", "POST", { name: dep.trim() })) setDep("");
              }}
            >
              <Input value={dep} onChange={(e) => setDep(e.target.value)} placeholder={t("name")} aria-label={t("name")} />
              <Button type="submit" variant="outline" loading={busy} disabled={!dep.trim()} icon={<Plus className="size-4" aria-hidden />}>
                {t("add")}
              </Button>
            </form>
          ) : null}
        </CardBody>
      </Card>
      <Card>
        <CardHeader title={t("locations")} icon={<MapPin className="size-4" strokeWidth={1.75} />} />
        <CardBody className="flex flex-col gap-4">
          {locations.length === 0 ? <p className="text-sm text-muted">{t("empty")}</p> : null}
          <ul className="divide-y divide-line">
            {locations.map((l) => (
              <li key={l.id} className="flex items-center gap-3 py-3 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="block font-bold">{l.name}</span>
                  <span className="block truncate text-muted">{[l.city, l.address].filter(Boolean).join(" · ")}</span>
                </span>
                {canEdit ? (
                  <Button variant="ghost" size="sm" onClick={() => call(`/v1/locations/${l.id}`, "DELETE")} icon={<Trash2 className="size-4" strokeWidth={1.75} aria-hidden />}>
                    {t("remove")}
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
          {canEdit ? (
            <form
              className="grid gap-3 sm:grid-cols-2"
              onSubmit={async (e) => {
                e.preventDefault();
                if (await call("/v1/locations", "POST", { name: loc.name.trim(), city: loc.city.trim(), address: loc.address.trim() || null, map_url: loc.map_url.trim() || null })) {
                  setLoc({ name: "", city: "", address: "", map_url: "" });
                }
              }}
            >
              <Input value={loc.name} onChange={(e) => setLoc({ ...loc, name: e.target.value })} placeholder={t("name")} aria-label={t("name")} />
              <Input value={loc.city} onChange={(e) => setLoc({ ...loc, city: e.target.value })} placeholder={t("city")} aria-label={t("city")} />
              <Input value={loc.address} onChange={(e) => setLoc({ ...loc, address: e.target.value })} placeholder={t("address")} aria-label={t("address")} />
              <Input value={loc.map_url} dir="ltr" onChange={(e) => setLoc({ ...loc, map_url: e.target.value })} placeholder={t("mapUrl")} aria-label={t("mapUrl")} />
              <Button type="submit" variant="outline" className="sm:col-span-2 sm:justify-self-start" loading={busy} disabled={!loc.name.trim() || !loc.city.trim()} icon={<Plus className="size-4" aria-hidden />}>
                {t("add")}
              </Button>
            </form>
          ) : null}
        </CardBody>
      </Card>
    </div>
  );
}
