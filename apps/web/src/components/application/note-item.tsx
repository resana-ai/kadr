"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Textarea } from "@resana/ui/input";
import { relativeTime } from "@resana/ui/jalali";
import { Menu } from "@resana/ui/menu";
import { useToast } from "@resana/ui/toast";
import { Lock, MoreHorizontal, Pencil, Trash2, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { Note } from "@/lib/types";

export function NoteItem({ note, mine, onChanged }: { note: Note; mine: boolean; onChanged: () => Promise<void> | void }) {
  const t = useTranslations("application");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [body, setBody] = useState(note.body);
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    try {
      await fn();
      await onChanged();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="group rounded-xl border border-line p-3 transition-colors hover:border-fg/15">
      <div className="flex items-center justify-between gap-2 text-xs text-muted">
        <span className="flex items-center gap-2 font-semibold text-fg">
          {note.author.name}
          {note.author.type === "agent" ? <Badge tone="violet">{t("agent")}</Badge> : null}
          {note.visibility === "private" ? <Lock className="size-3" aria-label={t("private")} /> : null}
        </span>
        <span className="flex items-center gap-1">
          {note.edited ? <span className="italic">{t("edited")}</span> : null}
          <span>{relativeTime(note.created_at, locale)}</span>
          {mine && !editing ? (
            <Menu
              label={t("noteActions")}
              trigger={(props) => (
                <button {...props} type="button" className="grid size-7 place-items-center rounded-lg opacity-60 hover:bg-fg/5 hover:opacity-100 focus-visible:opacity-100" aria-label={t("noteActions")}>
                  <MoreHorizontal className="size-4" aria-hidden />
                </button>
              )}
              items={[
                { id: "edit", label: common("edit"), icon: <Pencil className="size-4" aria-hidden />, onSelect: () => setEditing(true) },
                { id: "delete", label: common("delete"), icon: <Trash2 className="size-4" aria-hidden />, danger: true, onSelect: () => setConfirming(true) },
              ]}
            />
          ) : null}
        </span>
      </div>
      {editing ? (
        <div className="mt-2 flex flex-col gap-2">
          <Textarea value={body} onChange={(e) => setBody(e.target.value)} rows={3} aria-label={t("editNote")} autoFocus />
          <div className="flex justify-end gap-2">
            <Button
              size="sm"
              variant="ghost"
              onClick={() => {
                setBody(note.body);
                setEditing(false);
              }}
            ><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button
              size="sm"
              variant="solid"
              loading={busy}
              disabled={!body.trim() || body === note.body}
              onClick={() =>
                run(async () => {
                  await api(`/v1/notes/${note.id}`, { method: "PATCH", body: { body: body.trim() } });
                  setEditing(false);
                })
              }
            >
              {common("save")}
            </Button>
          </div>
        </div>
      ) : (
        <p className="mt-1.5 whitespace-pre-wrap text-sm leading-7">{note.body}</p>
      )}
      {confirming ? (
        <div role="alert" className="mt-2 flex items-center justify-between gap-2 rounded-xl bg-red-copper/8 px-3 py-2 text-xs">
          <span>{t("deleteNote")}</span>
          <span className="flex gap-1.5">
            <Button size="sm" variant="ghost" onClick={() => setConfirming(false)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button size="sm" variant="danger" loading={busy} onClick={() => run(() => api(`/v1/notes/${note.id}`, { method: "DELETE" }))}>
              {common("delete")}
            </Button>
          </span>
        </div>
      ) : null}
    </li>
  );
}
