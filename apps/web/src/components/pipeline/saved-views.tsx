"use client";

import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Switch } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bookmark, BookmarkPlus, Trash2, Users, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useMe } from "@/components/me-context";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export interface ViewFilters {
  q: string;
  bands: string[];
  review_only: boolean;
  view: "board" | "list";
}

interface SavedView {
  id: string;
  name: string;
  filters: Partial<ViewFilters>;
  shared: boolean;
  owner_id: string;
  job_id: string | null;
}

export function SavedViews({ jobId, current, onApply }: { jobId: string; current: ViewFilters; onApply: (filters: ViewFilters) => void }) {
  const t = useTranslations("views");
  const common = useTranslations("common");
  const toast = useToast();
  const me = useMe();
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [shared, setShared] = useState(false);
  const [busy, setBusy] = useState(false);
  const views = useQuery({
    queryKey: ["saved-views", "job_pipeline"],
    queryFn: () => api<{ items: SavedView[] }>("/v1/saved-views?scope=job_pipeline"),
  });
  const items = (views.data?.items ?? []).filter((v) => !v.job_id || v.job_id === jobId);

  async function save() {
    setBusy(true);
    try {
      await api("/v1/saved-views", { body: { name: name.trim(), scope: "job_pipeline", filters: current, shared, job_id: jobId } });
      toast.push({ tone: "success", title: t("saved") });
      setOpen(false);
      setName("");
      await client.invalidateQueries({ queryKey: ["saved-views", "job_pipeline"] });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    try {
      await api(`/v1/saved-views/${id}`, { method: "DELETE" });
      await client.invalidateQueries({ queryKey: ["saved-views", "job_pipeline"] });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label={t("label")}>
      <Bookmark className="size-4 text-muted" strokeWidth={1.75} aria-hidden />
      {items.map((v) => (
        <span key={v.id} className="inline-flex items-center rounded-full border border-line bg-surface text-xs">
          <button
            type="button"
            onClick={() =>
              onApply({
                q: v.filters.q ?? "",
                bands: v.filters.bands ?? [],
                review_only: Boolean(v.filters.review_only),
                view: v.filters.view === "list" ? "list" : "board",
              })
            }
            className={cn("inline-flex h-8 items-center gap-1 ps-3 font-semibold hover:text-accent", v.owner_id === me.user.id ? "pe-1" : "pe-3")}
          >
            {v.shared ? <Users className="size-3" aria-label={t("sharedView")} /> : null}
            {v.name}
          </button>
          {v.owner_id === me.user.id ? (
            <button type="button" onClick={() => void remove(v.id)} aria-label={t("delete", { name: v.name })} className="grid size-7 place-items-center rounded-full text-muted hover:text-danger-700">
              <Trash2 className="size-3" aria-hidden />
            </button>
          ) : null}
        </span>
      ))}
      <Button size="sm" variant="ghost" onClick={() => setOpen(true)} icon={<BookmarkPlus className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("save")}
      </Button>
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        title={t("saveTitle")}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setOpen(false)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button variant="primary" onClick={save} loading={busy} disabled={name.trim().length < 2}>
              {t("save")}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          <Field label={t("name")}>{(p) => <Input {...p} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} />}</Field>
          <Switch checked={shared} onChange={setShared} label={t("share")} />
          <p className="text-xs text-muted">{t("hint")}</p>
        </div>
      </Dialog>
    </div>
  );
}
