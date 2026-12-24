"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { formatNumber, relativeTime } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { BriefcaseBusiness, Check, ExternalLink, Link2, MonitorSmartphone, Plug, Puzzle, RefreshCw, ScanSearch, Trash2, UserPlus } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

type Device = {
  id: string;
  name: string;
  browser: string | null;
  version: string | null;
  user_id: string;
  user_name: string | null;
  created_at: string;
  last_seen_at: string | null;
  online: boolean;
};

type Devices = { items: Device[]; status: { devices: number; online: number; open_tasks: number; last_seen_at: string | null } };
type Extension = { state: "checking" | "missing" | "ready" | "paired"; version?: string };
type Pairing = { code: string; expires_at: string };

const WAIT_MS = 1500;
const PAIR_WATCH_MS = 3 * 60 * 1000;

async function core<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/companion/${path}`, { cache: "no-store", ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) } });
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error((body as { detail?: string; title?: string }).detail ?? (body as { title?: string }).title ?? `HTTP ${res.status}`);
  return body as T;
}

function useExtension(): [Extension, () => void] {
  const [found, setFound] = useState<Extension>({ state: "checking" });
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const ping = useCallback(() => {
    window.postMessage({ source: "resana-web", type: "ping" }, window.location.origin);
  }, []);
  useEffect(() => {
    const listen = (event: MessageEvent) => {
      if (event.source !== window || event.origin !== window.location.origin) return;
      const data = event.data as { source?: string; type?: string; paired?: boolean; version?: string } | null;
      if (!data || data.source !== "resana-overlay" || data.type !== "hello") return;
      if (timer.current) clearTimeout(timer.current);
      setFound({ state: data.paired ? "paired" : "ready", ...(data.version ? { version: data.version } : {}) });
    };
    window.addEventListener("message", listen);
    ping();
    timer.current = setTimeout(() => setFound((now) => (now.state === "checking" ? { state: "missing" } : now)), WAIT_MS);
    return () => {
      window.removeEventListener("message", listen);
      if (timer.current) clearTimeout(timer.current);
    };
  }, [ping]);
  return [found, ping];
}

export function CompanionSettings({ coreUrl, manager }: { coreUrl: string; manager: boolean }) {
  const t = useTranslations("settings.companion");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const client = useQueryClient();
  const [extension, ping] = useExtension();
  const [pairing, setPairing] = useState<Pairing | null>(null);
  const [busy, setBusy] = useState(false);
  const known = useRef<Set<string> | null>(null);

  const devices = useQuery({
    queryKey: ["companion-devices"],
    queryFn: () => core<Devices>("devices"),
    refetchInterval: pairing ? 2500 : 30_000,
  });

  useEffect(() => {
    const items = devices.data?.items;
    if (!items) return;
    if (pairing && known.current && items.some((d) => !known.current?.has(d.id))) {
      setPairing(null);
      ping();
      toast.push({ tone: "success", title: t("pairedTitle"), description: t("pairedBody") });
    }
    known.current = new Set(items.map((d) => d.id));
  }, [devices.data, pairing, ping, t, toast]);

  useEffect(() => {
    if (!pairing) return;
    const left = Math.max(0, Math.min(PAIR_WATCH_MS, new Date(pairing.expires_at).getTime() - Date.now()));
    const stop = setTimeout(() => setPairing(null), left);
    const again = setInterval(ping, 2500);
    return () => {
      clearTimeout(stop);
      clearInterval(again);
    };
  }, [pairing, ping]);

  async function pair() {
    setBusy(true);
    try {
      const started = await core<Pairing>("pairings", { method: "POST", body: "{}" });
      known.current = new Set((devices.data?.items ?? []).map((d) => d.id));
      setPairing(started);
      window.postMessage({ source: "resana-web", type: "pair", core: coreUrl, code: started.code }, window.location.origin);
    } catch (error) {
      toast.push({ tone: "error", title: t("pairFailed"), description: (error as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function unpair(device: Device) {
    try {
      await core<void>(`devices/${device.id}`, { method: "DELETE" });
      await client.invalidateQueries({ queryKey: ["companion-devices"] });
      toast.push({ tone: "success", title: t("unpaired", { name: device.name }) });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: (error as Error).message });
    }
  }

  const items = devices.data?.items ?? [];
  const status = devices.data?.status;

  return (
    <div className="flex flex-col gap-5">
      <meta name="resana-companion" content="1" />
      <Card>
        <CardHeader title={t("title")} description={t("body")} icon={<Puzzle strokeWidth={1.75} aria-hidden />} />
        <CardBody className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface-2 px-4 py-3">
            <div className="flex min-w-0 items-center gap-3">
              <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-fg/5 text-muted">
                <MonitorSmartphone className="size-[1.125rem]" strokeWidth={1.75} aria-hidden />
              </span>
              <div className="min-w-0">
                <p className="text-sm font-semibold">{t(`extension.${extension.state}`)}</p>
                <p className="text-xs text-muted">
                  {extension.state === "missing" ? t("install") : extension.version ? t("version", { version: extension.version }) : t("checking")}
                </p>
              </div>
            </div>
            {extension.state === "paired" ? (
              <Badge tone="success" className="gap-1">
                <Check className="size-3.5" aria-hidden />
                {t("pairedHere")}
              </Badge>
            ) : (
              <Button
                variant="primary"
                loading={busy}
                disabled={extension.state === "checking" || Boolean(pairing)}
                onClick={pair}
                icon={<Link2 className="size-4" aria-hidden />}
              >
                {t("pair")}
              </Button>
            )}
          </div>
          {pairing ? (
            <div role="status" className="flex flex-col gap-2 rounded-xl border border-accent/40 bg-accent/5 px-4 py-3">
              <p className="text-sm font-semibold">{t("confirmTitle")}</p>
              <p className="text-sm text-muted">{extension.state === "missing" ? t("enterCode") : t("confirmBody")}</p>
              <p dir="ltr" className="font-mono text-2xl font-bold tracking-[0.2em] tabular-nums">
                {pairing.code}
              </p>
              <p className="text-xs text-muted">{t("expires", { when: relativeTime(pairing.expires_at, locale) })}</p>
            </div>
          ) : null}
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title={t("devices")}
          description={status ? t("summary", { online: formatNumber(status.online, locale), total: formatNumber(status.devices, locale), tasks: status.open_tasks }) : manager ? t("devicesAll") : t("devicesMine")}
          action={
            <Button size="sm" variant="ghost" onClick={() => devices.refetch()} icon={<RefreshCw className="size-3.5" aria-hidden />}>
              {t("refresh")}
            </Button>
          }
        />
        {devices.isError ? (
          <p className="px-5 py-6 text-center text-sm text-muted">{t("unreachable")}</p>
        ) : items.length === 0 ? (
          <p className="px-5 py-6 text-center text-sm text-muted">{devices.isLoading ? t("loading") : t("none")}</p>
        ) : (
          <ul className="divide-y divide-line">
            {items.map((device) => (
              <li key={device.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3">
                <div className="min-w-0">
                  <p className="flex items-center gap-2 text-sm font-semibold">
                    <span className="truncate">{device.name}</span>
                    <Badge tone={device.online ? "success" : "neutral"}>{device.online ? t("online") : t("offline")}</Badge>
                  </p>
                  <p className="text-xs text-muted">
                    {[device.browser && device.version ? `${device.browser} ${device.version}` : device.browser, manager ? device.user_name : null, device.last_seen_at ? t("seen", { when: relativeTime(device.last_seen_at, locale) }) : t("neverSeen")]
                      .filter(Boolean)
                      .join(" · ")}
                  </p>
                </div>
                <Button size="sm" variant="ghost" onClick={() => unpair(device)} icon={<Trash2 className="size-3.5" aria-hidden />}>
                  {t("unpair")}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <CardHeader title={t("doesTitle")} description={t("doesBody")} />
        <CardBody>
          <ul className="grid gap-3 sm:grid-cols-2">
            {(
              [
                ["post", BriefcaseBusiness],
                ["applicants", ScanSearch],
                ["close", Trash2],
                ["profiles", UserPlus],
              ] as const
            ).map(([key, Icon]) => (
              <li key={key} className="flex items-start gap-3 rounded-xl border border-line p-3">
                <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-accent/10 text-accent">
                  <Icon className="size-4" strokeWidth={1.75} aria-hidden />
                </span>
                <span className="text-sm">
                  <span className="block font-semibold">{t(`does.${key}.title`)}</span>
                  <span className="block text-muted">{t(`does.${key}.body`)}</span>
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-xs text-muted">{t("privacy")}</p>
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title={t("servicesTitle")}
          description={t("servicesBody")}
          icon={<Plug strokeWidth={1.75} aria-hidden />}
          action={
            <a href={`${coreUrl}/integrations`} target="_blank" rel="noreferrer" className={buttonClass({ variant: "outline", size: "sm" })}>
              {t("servicesManage")}
              <ExternalLink className="size-3.5" aria-hidden />
            </a>
          }
        />
      </Card>
    </div>
  );
}
