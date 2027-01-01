"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Dialog } from "@resana/ui/dialog";
import { Avatar, Kbd } from "@resana/ui/feedback";
import { Input } from "@resana/ui/input";
import { formatNumber } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Clock, Columns3, Download, Filter, Flag, Keyboard, List, Lock, Search, Sparkles, ThumbsUp } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Fragment, type KeyboardEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ApplicationPanel } from "@/components/application/application-panel";
import { HireDialog } from "@/components/application/hire-dialog";
import { RejectDialog } from "@/components/application/reject-dialog";
import { BandBadge } from "@/components/chips";
import { ChannelIcon } from "@/components/jobs/channel-icon";
import { useMe } from "@/components/me-context";
import { BulkBar, exportApplications } from "@/components/pipeline/bulk-bar";
import { SavedViews, type ViewFilters } from "@/components/pipeline/saved-views";
import { api, apiAll } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import { stageName } from "@/lib/format";
import type { Card, Job, Pipeline } from "@/lib/types";

interface BoardData {
  pipeline: Pipeline;
  cards: Card[];
}

const PAGE_SIZE = 25;
const BANDS = ["A", "B", "C", "insufficient"] as const;

export function Board({ job, initial }: { job: Job; initial: BoardData }) {
  const t = useTranslations("pipeline");
  const common = useTranslations("common");
  const cats = useTranslations("stageCategory");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const client = useQueryClient();
  const me = useMe();
  const [view, setView] = useState<"board" | "list">(me.settings.default_view === "list" ? "list" : "board");
  const [q, setQ] = useState("");
  const [bands, setBands] = useState<string[]>([]);
  const [reviewOnly, setReviewOnly] = useState(false);
  const applications = useSearchParams().getAll("app");
  const linked = applications.length === 1 && applications[0] && /^app_[0-9A-Z]+$/.test(applications[0]) ? applications[0] : null;
  const [localId, setOpenId] = useState<string | null>(null);
  const openId = linked ?? localId;
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const [rejecting, setRejecting] = useState<Card | null>(null);
  const [hiring, setHiring] = useState<Card | null>(null);
  const [help, setHelp] = useState(false);
  const [moveMenu, setMoveMenu] = useState<Card | null>(null);
  const [pageIndex, setPageIndex] = useState(0);
  const [picked, setPicked] = useState<string[]>([]);
  const [exporting, setExporting] = useState(false);
  const refs = useRef(new Map<string, HTMLButtonElement>());
  const search = useRef<HTMLInputElement>(null);
  const restoreCard = useRef<string | null>(null);

  function closeApplication() {
    restoreCard.current = openId;
    setOpenId(null);
    if (!linked) return;
    const url = new URL(window.location.href);
    if (url.searchParams.get("app") !== linked) return;
    url.searchParams.delete("app");
    window.history.replaceState(null, "", url.href);
  }

  useEffect(() => {
    if (openId || !restoreCard.current) return;
    const target = refs.current.get(restoreCard.current) ?? search.current;
    restoreCard.current = null;
    target?.focus();
  }, [openId]);

  const { data } = useQuery({
    queryKey: ["board", job.id],
    initialData: initial,
    queryFn: async (): Promise<BoardData> => {
      const [pipeline, cards] = await Promise.all([
        api<Pipeline>(`/v1/jobs/${job.id}/pipeline`),
        apiAll<Card>(`/v1/jobs/${job.id}/applications?limit=100&status=active,rejection_scheduled,hired,rejected,withdrawn`),
      ]);
      return { pipeline, cards };
    },
  });

  const reload = useCallback(() => client.invalidateQueries({ queryKey: ["board", job.id] }), [client, job.id]);

  useEffect(() => {
    const source = new EventSource(`/api/kadr/v1/stream?job_id=${job.id}`);
    let timer: ReturnType<typeof setTimeout> | undefined;
    const bump = () => {
      clearTimeout(timer);
      timer = setTimeout(() => void reload(), 400);
    };
    for (const kind of ["application.created", "application.updated", "application.moved", "note.added", "vote.cast", "application.received"]) {
      source.addEventListener(kind, bump);
    }
    source.onmessage = bump;
    return () => {
      clearTimeout(timer);
      source.close();
    };
  }, [job.id, reload]);

  const stages = data.pipeline.stages;
  const filtered = useMemo(() => {
    const term = q.trim();
    return data.cards.filter(
      (c) =>
        (!term || c.display_name.includes(term) || (c.headline ?? "").includes(term)) &&
        (!bands.length || (c.band && bands.includes(c.band))) &&
        (!reviewOnly || c.needs_review),
    );
  }, [data.cards, q, bands, reviewOnly]);
  const names = useMemo(() => new Map(data.cards.map(card => [card.id, card.display_name])), [data.cards]);
  const selected = useMemo(() => picked.filter(id => names.has(id)), [picked, names]);
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const page = Math.min(pageIndex, pages - 1);
  const visible = filtered.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const visibleIds = new Set(visible.map(card => card.id));
  const toggle = useCallback((id: string) => setPicked((all) => (all.includes(id) ? all.filter((x) => x !== id) : [...all, id])), []);
  const allVisible = visible.length > 0 && visible.every((c) => selected.includes(c.id));
  const someVisible = visible.some((c) => selected.includes(c.id));
  const columns = useMemo(
    () => stages.map((s) => ({ stage: s, cards: filtered.filter((c) => c.stage_id === s.id && c.status !== "withdrawn") })),
    [stages, filtered],
  );

  const optimistic = useCallback(
    (cardId: string, stageId: string) => {
      client.setQueryData<BoardData>(["board", job.id], (old) =>
        old ? { ...old, cards: old.cards.map((c) => (c.id === cardId ? { ...c, stage_id: stageId, days_in_stage: 0 } : c)) } : old,
      );
    },
    [client, job.id],
  );

  const move = useCallback(
    async (card: Card, stageId: string) => {
      if (card.stage_id === stageId) return;
      const target = stages.find((s) => s.id === stageId);
      if (!target) return;
      if (target.category === "rejected") {
        setRejecting(card);
        return;
      }
      if (target.category === "hired") {
        setHiring(card);
        return;
      }
      const from = card.stage_id;
      optimistic(card.id, stageId);
      try {
        await api(`/v1/applications/${card.id}/move`, { body: { to_stage_id: stageId } });
        toast.push({
          tone: "success",
          title: t("moved", { name: card.display_name, stage: stageName(target, locale) }),
          duration: 10_000,
          countdown: true,
          action: {
            label: common("undo"),
            onAction: async () => {
              optimistic(card.id, from);
              try {
                await api(`/v1/applications/${card.id}/undo`, { body: {} });
              } finally {
                await reload();
              }
            },
          },
        });
        await reload();
      } catch (error) {
        optimistic(card.id, from);
        toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
      }
    },
    [stages, optimistic, toast, t, common, reload, locale],
  );

  function registerCard(id: string, node: HTMLButtonElement | null) {
    if (node) refs.current.set(id, node);
    else refs.current.delete(id);
  }

  function onCardKey(event: KeyboardEvent<HTMLButtonElement>, card: Card, row: number, col?: number) {
    if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || event.nativeEvent.isComposing) return;
    if (openId || rejecting || hiring || moveMenu || help) return;
    const key = event.key;
    if (key === "ArrowDown" || key === "j" || key === "ArrowUp" || key === "k") {
      const cards = col === undefined ? visible : columns[col]?.cards;
      const next = cards?.[row + (key === "j" || key === "ArrowDown" ? 1 : -1)];
      if (next) refs.current.get(next.id)?.focus();
    } else if (col !== undefined && ["ArrowLeft", "ArrowRight", "h", "l"].includes(key)) {
      const rtl = document.documentElement.dir === "rtl";
      const step = (key === "ArrowLeft" || key === "h") === rtl ? 1 : -1;
      for (let index = col + step; index >= 0 && index < columns.length; index += step) {
        const next = columns[index]?.cards[0];
        if (next) {
          refs.current.get(next.id)?.focus();
          break;
        }
      }
    } else if (key === "o") setOpenId(card.id);
    else if (key === "m" && job.capabilities.move) setMoveMenu(card);
    else if (key === "r" && job.capabilities.move) setRejecting(card);
    else if (key === "x" && job.capabilities.move) toggle(card.id);
    else if (key === "Escape") setPicked([]);
    else if (key === "?") setHelp(true);
    else return;
    event.preventDefault();
  }

  const total = data.cards.filter((c) => c.status === "active").length;
  const filters: ViewFilters = { q, bands, review_only: reviewOnly, view };

  function applyView(next: ViewFilters) {
    setPageIndex(0);
    setQ(next.q);
    setBands(next.bands);
    setReviewOnly(next.review_only);
    setView(next.view);
    setPicked([]);
  }

  async function exportAll() {
    setExporting(true);
    try {
      const rows = await exportApplications(job.id, filtered.length === data.cards.length ? [] : filtered.map((c) => c.id));
      toast.push({ tone: "success", title: t("exported", { count: formatNumber(rows, locale) }) });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <div role="radiogroup" aria-label={t("view")} className="inline-flex rounded-control border border-line bg-surface p-1">
            {(["board", "list"] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="radio"
                aria-checked={view === v}
                onClick={() => setView(v)}
                className={cn("inline-flex h-7 items-center gap-1.5 rounded-[0.4375rem] px-2.5 text-sm font-medium", view === v ? "bg-ink-950 text-white dark:bg-ink-100 dark:text-ink-950" : "text-muted hover:text-fg")}
              >
                {v === "board" ? <Columns3 className="size-4" strokeWidth={1.75} aria-hidden /> : <List className="size-4" strokeWidth={1.75} aria-hidden />}
                {t(v)}
              </button>
            ))}
          </div>
          <span className="text-sm text-muted">{t("activeCount", { count: formatNumber(total, locale) })}</span>
          <div className="flex w-full items-center gap-1 sm:ms-auto sm:w-auto">
            <label className="relative min-w-0 flex-1 sm:w-64 sm:flex-none">
              <span className="sr-only">{t("search")}</span>
              <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted" strokeWidth={1.75} aria-hidden />
              <Input ref={search} value={q} onChange={(e) => { setPageIndex(0); setQ(e.target.value); }} placeholder={t("search")} className="h-9 ps-9" />
            </label>
            {job.capabilities.export ? (
              <Button variant="ghost" size="sm" onClick={exportAll} loading={exporting} disabled={filtered.length === 0} icon={<Download className="size-4" strokeWidth={1.75} aria-hidden />}>
                {t("export")}
              </Button>
            ) : null}
            <Button variant="ghost" size="icon" onClick={() => setHelp(true)} aria-label={t("shortcuts")}>
              <Keyboard className="size-5" strokeWidth={1.75} aria-hidden />
            </Button>
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div role="group" aria-label={t("bandFilter")} className="flex flex-wrap items-center gap-1">
            <Filter className="me-1 size-4 text-muted" strokeWidth={1.75} aria-hidden />
            {BANDS.map((b) => (
              <button
                key={b}
                type="button"
                aria-pressed={bands.includes(b)}
                onClick={() => { setPageIndex(0); setBands(all => all.includes(b) ? all.filter(x => x !== b) : [...all, b]); }}
                className={cn("h-8 rounded-[0.5rem] border px-3 text-xs font-bold", bands.includes(b) ? "border-accent bg-accent/10 text-accent" : "border-line bg-surface text-muted hover:text-fg")}
              >
                {b === "insufficient" ? t("insufficient") : b}
              </button>
            ))}
            <button
              type="button"
              aria-pressed={reviewOnly}
              onClick={() => { setPageIndex(0); setReviewOnly(v => !v); }}
              className={cn("h-8 rounded-[0.5rem] border px-3 text-xs font-semibold", reviewOnly ? "border-accent bg-accent/10 text-accent" : "border-line bg-surface text-muted hover:text-fg")}
            >
              {t("needsReview")}
            </button>
          </div>
          <SavedViews jobId={job.id} current={filters} onApply={applyView} />
        </div>
      </div>

      {view === "list" && pages > 1 && (
        <nav aria-label={t("list")} className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <Button variant="outline" size="sm" onClick={() => setPageIndex(page - 1)} disabled={page === 0}>{common("previous")}</Button>
          <span aria-live="polite" className="tabular-nums text-muted">{t("pageOf", { page: page + 1, pages })}</span>
          <Button variant="outline" size="sm" onClick={() => setPageIndex(page + 1)} disabled={page === pages - 1}>{common("next")}</Button>
        </nav>
      )}
      {view === "board" ? (
        <div className="-mx-4 overflow-x-auto px-4 pb-4 sm:-mx-6 sm:px-6 lg:-mx-8 lg:px-8">
          <div className="flex min-h-[60dvh] gap-3">
            {columns.map(({ stage, cards }, colIndex) => (
              <section
                key={stage.id}
                aria-labelledby={`col-${stage.id}`}
                onDragOver={(e) => {
                  if (!dragging) return;
                  e.preventDefault();
                  setOver(stage.id);
                }}
                onDragLeave={() => setOver((o) => (o === stage.id ? null : o))}
                onDrop={(e) => {
                  e.preventDefault();
                  const card = data.cards.find((c) => c.id === dragging);
                  setDragging(null);
                  setOver(null);
                  if (card) void move(card, stage.id);
                }}
                className={cn(
                  "flex w-72 shrink-0 flex-col rounded-card border bg-surface-2 transition-[border-color,background-color] duration-150",
                  over === stage.id ? "border-accent/60 bg-accent/[0.06]" : "border-transparent",
                )}
              >
                <header className="flex items-center justify-between gap-2 px-3.5 pb-2.5 pt-3.5">
                  <h2 id={`col-${stage.id}`} className="flex min-w-0 items-center gap-2 text-sm font-bold">
                    <span
                      aria-hidden
                      className={cn(
                        "size-2 rounded-full",
                        stage.category === "hired" ? "bg-success" : stage.category === "rejected" ? "bg-red-copper" : stage.category === "offer" ? "bg-copper" : stage.category === "interview" ? "bg-sky" : "bg-violet",
                      )}
                    />
                    <span className="truncate">{stageName(stage, locale)}</span>
                    {stage.anonymous ? <Lock className="size-3 text-muted" aria-label={t("anonymousStage")} /> : null}
                  </h2>
                  <span className="text-xs font-semibold tabular-nums text-muted">{formatNumber(cards.length, locale)}</span>
                </header>
                <ul className="flex flex-1 flex-col gap-2 overflow-y-auto px-2 pb-3" aria-label={stageName(stage, locale)}>
                  {cards.map((card, rowIndex) => {
                    const checked = selected.includes(card.id);
                    return (
                      <li key={card.id} className="group/card relative">
                        <button
                          ref={(node) => registerCard(card.id, node)}
                          type="button"
                          draggable={job.capabilities.move}
                          onDragStart={(e) => {
                            setDragging(card.id);
                            e.dataTransfer.effectAllowed = "move";
                            e.dataTransfer.setData("text/plain", card.id);
                          }}
                          onDragEnd={() => {
                            setDragging(null);
                            setOver(null);
                          }}
                          onKeyDown={(event) => onCardKey(event, card, rowIndex, colIndex)}
                          onClick={() => setOpenId(card.id)}
                          aria-label={t("cardLabel", { name: card.display_name, stage: stageName(stage, locale) })}
                          className={cn(
                            "group flex w-full flex-col gap-2 rounded-xl border bg-surface p-3 text-start shadow-[var(--shadow-soft)] transition-[transform,box-shadow,border-color] duration-150 hover:-translate-y-0.5 hover:border-accent/30",
                            dragging === card.id && "opacity-50",
                            checked ? "border-accent ring-2 ring-accent/25" : "border-line focus-visible:border-accent/50",
                            card.sla_breached && "border-s-4 border-s-red-copper",
                          )}
                        >
                          <span className="flex items-start justify-between gap-2">
                            <span className="flex min-w-0 items-center gap-2">
                              {card.anonymized ? (
                                <span className="grid size-7 shrink-0 place-items-center rounded-full bg-accent/12 text-accent">
                                  <Lock className="size-3.5" strokeWidth={1.75} aria-hidden />
                                </span>
                              ) : (
                                <Avatar name={card.display_name} size={28} />
                              )}
                              <span className="truncate text-sm font-bold">{card.display_name}</span>
                            </span>
                            {card.band ? <BandBadge band={card.band} status={card.screening_status} /> : null}
                          </span>
                          {card.headline ? <span className="line-clamp-1 text-xs text-muted">{card.headline}</span> : null}
                          <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                            {card.band ? null : <BandBadge band={null} status={card.screening_status} />}
                            <span className="inline-flex items-center gap-1">
                              <ChannelIcon channel={card.source.channel ?? card.source.type} className="size-3" />
                              {t(`sources.${card.source.type}`)}
                            </span>
                            <span className={cn("inline-flex items-center gap-1", card.sla_breached && "font-semibold text-danger-700 dark:text-red-copper")}>
                              <Clock className="size-3" aria-hidden />
                              {common("days", { count: card.days_in_stage })}
                            </span>
                            {card.needs_review ? (
                              <span className="inline-flex items-center gap-1 font-semibold text-accent">
                                <Sparkles className="size-3" aria-hidden />
                                {t("review")}
                              </span>
                            ) : null}
                            {card.knockout_flags.length ? (
                              <span className="inline-flex items-center gap-1 font-semibold text-copper-700 dark:text-copper">
                                <Flag className="size-3" aria-hidden />
                                {t("knockout")}
                              </span>
                            ) : null}
                            {card.votes.count ? (
                              <span className="inline-flex items-center gap-1">
                                <ThumbsUp className="size-3" aria-hidden />
                                {formatNumber(card.votes.count, locale)}
                              </span>
                            ) : null}
                            {card.status === "rejection_scheduled" ? <Badge tone="copper">{t("rejectionScheduled")}</Badge> : null}
                          </span>
                        </button>
                        {job.capabilities.move ? (
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggle(card.id)}
                            aria-label={t("select", { name: card.display_name })}
                            className={cn(
                              "absolute bottom-3 end-3 size-4 cursor-pointer rounded border-line accent-sky-700 transition-opacity",
                              checked || selected.length ? "opacity-100" : "opacity-0 group-hover/card:opacity-100 focus-visible:opacity-100",
                            )}
                          />
                        ) : null}
                      </li>
                    );
                  })}
                  {cards.length === 0 ? (
                    <li className="grid flex-1 place-items-center rounded-xl border border-dashed border-line px-3 py-8 text-center text-xs text-muted">
                      {t("emptyColumn")}
                    </li>
                  ) : null}
                </ul>
              </section>
            ))}
          </div>
        </div>
      ) : (
        <div className="surface-card overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-line text-xs text-muted">
                {job.capabilities.move ? (
                  <th scope="col" className="w-10 ps-4 py-3">
                    <input
                      type="checkbox"
                      checked={allVisible}
                      ref={(node) => {
                        if (node) node.indeterminate = someVisible && !allVisible;
                      }}
                      onChange={() => setPicked(current => allVisible
                        ? current.filter(id => !visibleIds.has(id))
                        : Array.from(new Set([...current, ...visibleIds]))
                      )}
                      aria-label={t("selectAll", { count: visible.length })}
                      className="size-4 cursor-pointer rounded border-line accent-sky-700"
                    />
                  </th>
                ) : null}
                <th scope="col" className="px-4 py-3 text-start font-medium">{t("candidate")}</th>
                <th scope="col" className="px-3 py-3 text-start font-medium">{t("stage")}</th>
                <th scope="col" className="px-3 py-3 text-start font-medium">{t("band")}</th>
                <th scope="col" className="px-3 py-3 text-start font-medium">{t("source")}</th>
                <th scope="col" className="px-4 py-3 text-end font-medium">{t("inStage")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {visible.map((card, rowIndex) => (
                <tr key={card.id} className={cn("cursor-pointer hover:bg-fg/[0.02]", selected.includes(card.id) && "bg-accent/[0.06]")} onClick={() => setOpenId(card.id)}>
                  {job.capabilities.move ? (
                    <td className="ps-4 py-3" onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        checked={selected.includes(card.id)}
                        onChange={() => toggle(card.id)}
                        aria-label={t("select", { name: card.display_name })}
                        className="size-4 cursor-pointer rounded border-line accent-sky-700"
                      />
                    </td>
                  ) : null}
                  <td className="px-4 py-3">
                    <button
                      ref={(node) => registerCard(card.id, node)}
                      type="button"
                      className="font-semibold hover:underline"
                      onKeyDown={(event) => onCardKey(event, card, rowIndex)}
                      onClick={() => setOpenId(card.id)}
                    >
                      {card.display_name}
                    </button>
                    {card.headline ? <p className="text-xs text-muted">{card.headline}</p> : null}
                  </td>
                  <td className="px-3 py-3">{stageName(stages.find((s) => s.id === card.stage_id) ?? { name: "" }, locale)}</td>
                  <td className="px-3 py-3">
                    <BandBadge band={card.band} status={card.screening_status} />
                  </td>
                  <td className="px-3 py-3 text-muted">{t(`sources.${card.source.type}`)}</td>
                  <td className="px-4 py-3 text-end tabular-nums">{common("days", { count: card.days_in_stage })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Dialog open={openId !== null} onClose={closeApplication} side title={t("applicationFor", { job: job.title })} closeLabel={common("close")}>
        {openId ? (
          <ApplicationPanel
            key={openId}
            applicationId={openId}
            stages={stages.map((s) => ({ id: s.id, name: stageName(s, locale), category: s.category }))}
            team={job.team}
            onChanged={() => void reload()}
          />
        ) : null}
      </Dialog>

      <Dialog open={moveMenu !== null} onClose={() => setMoveMenu(null)} title={t("moveTo", { name: moveMenu?.display_name ?? "" })} size="sm">
        <ul className="flex flex-col gap-1">
          {stages.map((s, index) => (
            <li key={s.id}>
              <button
                type="button"
                disabled={moveMenu?.stage_id === s.id}
                onClick={() => {
                  const card = moveMenu;
                  setMoveMenu(null);
                  if (card) void move(card, s.id);
                }}
                className="flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-sm hover:bg-fg/5 disabled:opacity-40"
              >
                <span className="flex items-center gap-2">
                  <Kbd>{formatNumber(index + 1, locale)}</Kbd>
                  {stageName(s, locale)}
                </span>
                <span className="text-xs text-muted">{cats(s.category)}</span>
              </button>
            </li>
          ))}
        </ul>
      </Dialog>

      <Dialog open={help} onClose={() => setHelp(false)} title={t("shortcuts")} size="sm">
        <dl className="grid grid-cols-[auto_1fr] items-center gap-x-4 gap-y-2.5 text-sm">
          {[
            ["j / k", t("keys.vertical")],
            ["h / l", t("keys.horizontal")],
            ["Enter", t("keys.open")],
            ["m", t("keys.move")],
            ["r", t("keys.reject")],
            ["x", t("keys.select")],
            ["Esc", t("keys.clear")],
            ["Ctrl K", t("keys.search")],
          ].map(([k, label]) => (
            <Fragment key={k}>
              <dt>
                <Kbd>{k}</Kbd>
              </dt>
              <dd className="text-muted">{label}</dd>
            </Fragment>
          ))}
        </dl>
      </Dialog>

      {selected.length ? (
        <BulkBar
          jobId={job.id}
          selected={selected}
          names={names}
          stages={stages.map((s) => ({ id: s.id, name: stageName(s, locale), category: s.category }))}
          team={job.team}
          canExport={Boolean(job.capabilities.export)}
          onDone={() => {
            setPicked([]);
            void reload();
          }}
          onClear={() => setPicked([])}
        />
      ) : null}

      {rejecting ? (
        <RejectDialog
          applicationId={rejecting.id}
          displayName={rejecting.display_name}
          open
          onClose={() => setRejecting(null)}
          onDone={() => void reload()}
        />
      ) : null}
      {hiring ? (
        <HireDialog applicationId={hiring.id} displayName={hiring.display_name} open onClose={() => setHiring(null)} onDone={() => void reload()} />
      ) : null}
    </div>
  );
}
