"use client";

import { Button } from "@resana/ui/button";
import { Input } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, Link2, X } from "lucide-react";
import { useLocale } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { useMe } from "@/components/me-context";

type Filter = { q?: string; status: string };
type Pin = { id: string; name: string; filters: Filter };

export function JobPins({ filters, apply }: { filters: Filter; apply: (filters: Filter) => void }) {
  const fa = useLocale() === "fa";
  const me = useMe();
  const client = useQueryClient();
  const queryKey = ["saved-views", me.org.id, me.user.id, "jobs"];
  const views = useQuery({
    queryKey,
    queryFn: () => api<{ items: Pin[] }>("/v1/saved-views?scope=jobs"),
  });
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  function failed() {
    toast.push({ tone: "error", title: fa ? "عملیات انجام نشد. دوباره تلاش کنید." : "Something went wrong. Please try again." });
  }
  async function save(remove?: string) {
    if (busy) return;
    setBusy(true);
    try {
      if (remove) await api("/v1/saved-views/" + remove, { method: "DELETE" });
      else await api("/v1/saved-views", { body: { name: name.trim(), scope: "jobs", filters } });
      await client.invalidateQueries({ queryKey });
      if (!remove) setName("");
    } catch { failed(); } finally { setBusy(false); }
  }
  async function share() {
    try {
      const safe = new URL(window.location.pathname, window.location.origin);
      safe.searchParams.set("status", filters.status);
      await navigator.clipboard.writeText(safe.href);
      toast.push({ tone: "success", title: fa ? "پیوند وضعیت بدون جست‌وجوی خصوصی کپی شد." : "Status link copied without the private search." });
    } catch { failed(); }
  }
  return (
    <details className="mb-5 border-b border-line pb-3 text-sm">
      <summary className="w-fit cursor-pointer font-medium">{fa ? "نماهای سنجاق‌شدهٔ من" : "My pinned views"}</summary>
      <div className="mt-3 flex flex-wrap gap-2">
        {views.data?.items.map(pin => (
          <span key={pin.id} className="inline-flex min-w-0 max-w-full items-center rounded-control border border-line">
            <button type="button" className="truncate px-3 py-2 font-medium hover:underline" onClick={() => apply(pin.filters)}>
              <bdi>{pin.name}</bdi>
            </button>
            <Button variant="ghost" size="icon" disabled={busy} onClick={() => save(pin.id)}
              aria-label={(fa ? "حذف " : "Unpin ") + pin.name}><X aria-hidden className="size-4" /></Button>
          </span>
        ))}
        {views.isError && <Button variant="outline" onClick={() => void views.refetch()}>{fa ? "تلاش دوباره" : "Retry"}</Button>}
      </div>
      <form className="mt-3 flex flex-wrap items-center gap-2" onSubmit={e => { e.preventDefault(); if(name.trim()) void save(); }}>
        <Input aria-label={fa ? "نام نما" : "View name"} placeholder={fa ? "نام نما" : "View name"} value={name}
          maxLength={120} onChange={e => setName(e.target.value)} className="sm:max-w-xs" />
        <Button disabled={!name.trim() || busy} type="submit"><Bookmark aria-hidden />{fa ? "ثبت نما" : "Pin view"}</Button>
        <Button variant="outline" type="button" onClick={share}><Link2 aria-hidden />{fa ? "کپی پیوند وضعیت" : "Copy status link"}</Button>
      </form>
      <p className="mt-2 text-xs text-muted">{fa ? "نام و عبارت جست‌وجو فقط برای شما ذخیره می‌شوند. پیوند فقط وضعیت را دارد." : "Only you can see your saved search and name. Links share just the status."}</p>
    </details>
  );
}
