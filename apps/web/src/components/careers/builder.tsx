"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Input, Textarea } from "@resana/ui/input";
import { formatDateTime } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { ArrowDown, ArrowUp, Eye, Globe, History, Palette, Plus, Rocket, Save, Trash2, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Refine } from "@/components/refine";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { CareersDraft, CareersSiteView, LocalizedText } from "@/lib/types";

type Lang = "en" | "fa";
const ALL_SECTIONS = ["intro", "benefits", "team", "jobs", "faq"] as const;

function text(value: LocalizedText | string | null | undefined): LocalizedText {
  if (!value) return { en: "", fa: "" };
  if (typeof value === "string") return { en: value, fa: value };
  return { en: value.en ?? "", fa: value.fa ?? "" };
}

interface State {
  slug: string;
  headline: LocalizedText;
  intro: LocalizedText;
  benefits: LocalizedText[];
  faq: { q: LocalizedText; a: LocalizedText }[];
  team: { name: string; role: LocalizedText; photo_url: string }[];
  accent: string;
  logo_url: string;
  sections: string[];
}

function fromDraft(site: CareersSiteView): State {
  const draft: CareersDraft = site.draft ?? {};
  return {
    slug: site.slug,
    headline: text(draft.headline),
    intro: text(draft.intro),
    benefits: (draft.benefits ?? []).map(text),
    faq: (draft.faq ?? []).map((f) => ({ q: text(f.q), a: text(f.a) })),
    team: (draft.team ?? []).map((m) => ({ name: m.name, role: text(m.role), photo_url: m.photo_url ?? "" })),
    accent: draft.theme?.accent ?? "#7c3aed",
    logo_url: draft.theme?.logo_url ?? "",
    sections: draft.sections?.length ? draft.sections : ["intro", "benefits", "jobs", "faq"],
  };
}

export function CareersBuilder({ initial, careersUrl, canPublish }: { initial: CareersSiteView; careersUrl: string; canPublish: boolean }) {
  const t = useTranslations("careersBuilder");
  const appLocale = useLocale() as Lang;
  const toast = useToast();
  const [site, setSite] = useState(initial);
  const [state, setState] = useState<State>(() => fromDraft(initial));
  const [lang, setLang] = useState<Lang>(appLocale);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [domain, setDomain] = useState("");

  function patch(next: Partial<State>) {
    setState((s) => ({ ...s, ...next }));
    setDirty(true);
  }

  function payload() {
    const strip = (v: LocalizedText) => ({ en: v.en.trim(), fa: v.fa.trim() });
    return {
      slug: state.slug !== site.slug ? state.slug : undefined,
      headline: strip(state.headline),
      intro: strip(state.intro),
      benefits: state.benefits.map(strip).filter((b) => b.en || b.fa),
      faq: state.faq.map((f) => ({ q: strip(f.q), a: strip(f.a) })).filter((f) => (f.q.en || f.q.fa) && (f.a.en || f.a.fa)),
      team: state.team.filter((m) => m.name.trim()).map((m) => ({ name: m.name.trim(), role: strip(m.role), photo_url: m.photo_url.trim() || null })),
      theme: { accent: /^#[0-9a-fA-F]{6}$/.test(state.accent) ? state.accent : null, logo_url: state.logo_url.trim() || null },
      sections: state.sections,
    };
  }

  async function act<T>(name: string, run: () => Promise<T>, done?: (value: T) => string) {
    setBusy(name);
    try {
      const value = await run();
      if (done) toast.push({ tone: "success", title: done(value) });
      return value;
    } catch (error) {
      const conflict = error instanceof ApiError && error.status === 412;
      toast.push({ tone: "error", title: conflict ? t("conflict") : t("failed"), description: error instanceof ApiError && !conflict ? error.message : undefined });
      return null;
    } finally {
      setBusy(null);
    }
  }

  async function save(): Promise<CareersSiteView | null> {
    const next = await act(
      "save",
      () => api<CareersSiteView>("/v1/careers-site", { method: "PUT", body: payload(), headers: { "If-Match": `"${site.version}"` } }),
      () => t("saved"),
    );
    if (next) {
      setSite(next);
      setDirty(false);
    }
    return next;
  }

  async function preview() {
    if (dirty && !(await save())) return;
    const link = await act("preview", () => api<{ url: string }>("/v1/careers-site/preview", { method: "POST" }));
    if (link) window.open(link.url, "_blank", "noopener,noreferrer");
  }

  async function publish() {
    if (dirty && !(await save())) return;
    const next = await act("publish", () => api<CareersSiteView>("/v1/careers-site/publish", { method: "POST" }), (v) => t("published", { version: v.published_version }));
    if (next) setSite(next);
  }

  async function rollback(version: number) {
    const next = await act("rollback", () => api<CareersSiteView>(`/v1/careers-site/versions/${version}/rollback`, { method: "POST" }), () => t("rolledBack", { version }));
    if (next) {
      setSite(next);
      setState(fromDraft(next));
      setDirty(false);
    }
  }

  async function connectDomain() {
    const value = domain.trim().toLowerCase();
    if (!value) return;
    const info = await act("domain", () => api<CareersSiteView["domain"]>("/v1/careers-site/domains", { method: "POST", body: { domain: value } }));
    if (info) {
      setSite((s) => ({ ...s, custom_domain: value, domain: info }));
      setDomain("");
    }
  }

  async function disconnectDomain() {
    if (!site.custom_domain) return;
    const name = site.custom_domain;
    const ok = await act("domain", () => api(`/v1/careers-site/domains/${encodeURIComponent(name)}`, { method: "DELETE" }));
    if (ok !== null) setSite((s) => ({ ...s, custom_domain: null, domain: {} }));
  }

  function moveSection(index: number, delta: number) {
    const next = [...state.sections];
    const target = index + delta;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target] as string, next[index] as string];
    patch({ sections: next });
  }

  const dir = lang === "fa" ? "rtl" : "ltr";
  const pick = (v: LocalizedText) => v[lang] || v[lang === "en" ? "fa" : "en"];
  const live = `${careersUrl}${appLocale === "fa" ? "/fa" : ""}/c/${site.slug}`;

  return (
    <div className="flex flex-col gap-6">
      {site.suspended ? <p className="rounded-xl bg-red-copper/10 px-4 py-3 text-sm text-danger-700 dark:text-red-copper">{t("suspended")}</p> : null}
      <div className="surface-card sticky top-2 z-10 flex flex-wrap items-center gap-3 px-4 py-3">
        <div role="radiogroup" aria-label={t("language")} className="inline-flex rounded-control border border-line bg-surface p-1 text-sm">
          {(["en", "fa"] as const).map((l) => (
            <button key={l} type="button" role="radio" aria-checked={lang === l} onClick={() => setLang(l)} className={cn("rounded-[0.4375rem] px-4 py-1.5", lang === l ? "bg-fg text-bg" : "text-muted hover:text-fg")}>
              {l === "en" ? t("english") : t("persian")}
            </button>
          ))}
        </div>
        <span className="text-sm text-muted">{dirty ? t("unsaved") : site.published_version ? t("published", { version: site.published_version }) : t("notPublished")}</span>
        <div className="ms-auto flex flex-wrap gap-2">
          <Button variant="outline" onClick={save} loading={busy === "save"} disabled={!dirty || busy !== null} icon={<Save className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("save")}
          </Button>
          <Button variant="ghost" onClick={preview} loading={busy === "preview"} disabled={busy !== null} icon={<Eye className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("preview")}
          </Button>
          {canPublish ? (
            <Button variant="primary" onClick={publish} loading={busy === "publish"} disabled={busy !== null} icon={<Rocket className="size-4" strokeWidth={1.75} aria-hidden />}>
              {t("publish")}
            </Button>
          ) : null}
          {site.published_version ? (
            <a href={live} target="_blank" rel="noreferrer noopener" className={buttonClass({ variant: "ghost" })}>
              <Globe className="size-4" strokeWidth={1.75} aria-hidden />
              {t("openSite")}
            </a>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1.2fr_1fr]">
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title={t("content")} />
            <CardBody className="flex flex-col gap-5" dir={dir}>
              <label className="flex flex-col gap-1.5 text-sm font-medium">
                {t("headline")}
                <Input value={state.headline[lang]} maxLength={200} onChange={(e) => patch({ headline: { ...state.headline, [lang]: e.target.value } })} />
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium">
                {t("intro")}
                <Textarea value={state.intro[lang]} rows={4} maxLength={2000} onChange={(e) => patch({ intro: { ...state.intro, [lang]: e.target.value } })} />
              </label>
              <Refine
                key={lang}
                maxLength={2000}
                surface="careers_page"
                field="Introduction on the company's careers page"
                facts={{ headline: state.headline[lang] }}
                actions={["clearer", "shorten", "friendly", "inclusive", "fix"]}
                value={state.intro[lang]}
                onChange={(text) => patch({ intro: { ...state.intro, [lang]: text } })}
              />
              <fieldset className="flex flex-col gap-2">
                <legend className="mb-1 text-sm font-medium">{t("benefits")}</legend>
                {state.benefits.map((b, i) => (
                  <div key={i} className="flex gap-2">
                    <Input aria-label={t("benefit", { index: i + 1 })} value={b[lang]} maxLength={200} onChange={(e) => patch({ benefits: state.benefits.map((x, j) => (j === i ? { ...x, [lang]: e.target.value } : x)) })} />
                    <Button type="button" variant="ghost" size="icon" aria-label={t("remove")} onClick={() => patch({ benefits: state.benefits.filter((_, j) => j !== i) })}>
                      <X className="size-4" aria-hidden />
                    </Button>
                  </div>
                ))}
                <Button type="button" variant="ghost" size="sm" className="self-start" onClick={() => patch({ benefits: [...state.benefits, { en: "", fa: "" }] })} icon={<Plus className="size-4" aria-hidden />}>
                  {t("addBenefit")}
                </Button>
              </fieldset>
              <fieldset className="flex flex-col gap-3">
                <legend className="mb-1 text-sm font-medium">{t("faq")}</legend>
                {state.faq.map((f, i) => (
                  <div key={i} className="flex flex-col gap-2 rounded-xl border border-line p-3">
                    <Input aria-label={t("question")} placeholder={t("question")} value={f.q[lang]} onChange={(e) => patch({ faq: state.faq.map((x, j) => (j === i ? { ...x, q: { ...x.q, [lang]: e.target.value } } : x)) })} />
                    <Textarea aria-label={t("answer")} placeholder={t("answer")} rows={2} value={f.a[lang]} onChange={(e) => patch({ faq: state.faq.map((x, j) => (j === i ? { ...x, a: { ...x.a, [lang]: e.target.value } } : x)) })} />
                    <Button type="button" variant="ghost" size="sm" className="self-end" onClick={() => patch({ faq: state.faq.filter((_, j) => j !== i) })} icon={<Trash2 className="size-4" strokeWidth={1.75} aria-hidden />}>
                      {t("remove")}
                    </Button>
                  </div>
                ))}
                <Button type="button" variant="ghost" size="sm" className="self-start" onClick={() => patch({ faq: [...state.faq, { q: { en: "", fa: "" }, a: { en: "", fa: "" } }] })} icon={<Plus className="size-4" aria-hidden />}>
                  {t("addFaq")}
                </Button>
              </fieldset>
              <fieldset className="flex flex-col gap-3">
                <legend className="mb-1 text-sm font-medium">{t("team")}</legend>
                {state.team.map((m, i) => (
                  <div key={i} className="grid gap-2 rounded-xl border border-line p-3 sm:grid-cols-2">
                    <Input aria-label={t("memberName")} placeholder={t("memberName")} value={m.name} onChange={(e) => patch({ team: state.team.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)) })} />
                    <Input aria-label={t("memberRole")} placeholder={t("memberRole")} value={m.role[lang]} onChange={(e) => patch({ team: state.team.map((x, j) => (j === i ? { ...x, role: { ...x.role, [lang]: e.target.value } } : x)) })} />
                    <Input aria-label={t("memberPhoto")} placeholder="https://" dir="ltr" value={m.photo_url} className="sm:col-span-2" onChange={(e) => patch({ team: state.team.map((x, j) => (j === i ? { ...x, photo_url: e.target.value } : x)) })} />
                    <Button type="button" variant="ghost" size="sm" className="justify-self-end sm:col-span-2" onClick={() => patch({ team: state.team.filter((_, j) => j !== i) })} icon={<Trash2 className="size-4" strokeWidth={1.75} aria-hidden />}>
                      {t("remove")}
                    </Button>
                  </div>
                ))}
                <Button type="button" variant="ghost" size="sm" className="self-start" onClick={() => patch({ team: [...state.team, { name: "", role: { en: "", fa: "" }, photo_url: "" }] })} icon={<Plus className="size-4" aria-hidden />}>
                  {t("addMember")}
                </Button>
              </fieldset>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title={t("design")} icon={<Palette className="size-4" strokeWidth={1.75} />} />
            <CardBody className="grid gap-5 sm:grid-cols-2">
              <label className="flex flex-col gap-1.5 text-sm font-medium">
                {t("accent")}
                <span className="flex items-center gap-2">
                  <input type="color" value={/^#[0-9a-fA-F]{6}$/.test(state.accent) ? state.accent : "#7c3aed"} onChange={(e) => patch({ accent: e.target.value })} className="h-10 w-14 cursor-pointer rounded-control border border-line bg-surface" aria-label={t("accent")} />
                  <Input value={state.accent} dir="ltr" maxLength={7} onChange={(e) => patch({ accent: e.target.value })} aria-label={t("accent")} />
                </span>
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium">
                {t("logo")}
                <Input value={state.logo_url} dir="ltr" placeholder="https://" onChange={(e) => patch({ logo_url: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1.5 text-sm font-medium sm:col-span-2">
                {t("slug")}
                <span className="flex items-center gap-1 text-sm" dir="ltr">
                  <span className="text-muted">{careersUrl.replace(/^https?:\/\//, "")}/c/</span>
                  <Input value={state.slug} pattern="[a-z0-9-]{3,60}" onChange={(e) => patch({ slug: e.target.value.toLowerCase() })} />
                </span>
                <span className="text-xs font-normal text-muted">{t("slugHint")}</span>
              </label>
              <fieldset className="sm:col-span-2">
                <legend className="mb-2 text-sm font-medium">{t("sections")}</legend>
                <ul className="flex flex-col gap-2">
                  {[...state.sections, ...ALL_SECTIONS.filter((s) => !state.sections.includes(s))].map((section) => {
                    const on = state.sections.includes(section);
                    const index = state.sections.indexOf(section);
                    return (
                      <li key={section} className="flex items-center gap-3 rounded-xl border border-line px-3 py-2 text-sm">
                        <label className="flex flex-1 cursor-pointer items-center gap-3">
                          <input
                            type="checkbox"
                            checked={on}
                            disabled={section === "jobs"}
                            onChange={(e) => patch({ sections: e.target.checked ? [...state.sections, section] : state.sections.filter((s) => s !== section) })}
                            className="size-4 accent-sky-700"
                          />
                          {t(`section.${section}`)}
                        </label>
                        {on ? (
                          <span className="flex gap-1">
                            <Button type="button" variant="ghost" size="sm" aria-label={t("moveUp")} disabled={index === 0} onClick={() => moveSection(index, -1)}>
                              <ArrowUp className="size-4" aria-hidden />
                            </Button>
                            <Button type="button" variant="ghost" size="sm" aria-label={t("moveDown")} disabled={index === state.sections.length - 1} onClick={() => moveSection(index, 1)}>
                              <ArrowDown className="size-4" aria-hidden />
                            </Button>
                          </span>
                        ) : null}
                      </li>
                    );
                  })}
                </ul>
              </fieldset>
            </CardBody>
          </Card>
        </div>

        <div className="flex flex-col gap-6">
          <Card className="overflow-hidden">
            <CardHeader title={t("livePreview")} icon={<Eye className="size-4" strokeWidth={1.75} />} />
            <div dir={dir} lang={lang} className="flex flex-col gap-5 p-6" style={{ ["--accent" as string]: /^#[0-9a-fA-F]{6}$/.test(state.accent) ? state.accent : "#7c3aed" }}>
              <div className="h-1.5 w-16 rounded-full" style={{ background: "var(--accent)" }} />
              <h2 className="text-balance text-2xl font-bold leading-tight">{pick(state.headline) || "—"}</h2>
              {state.sections.map((section) =>
                section === "intro" && pick(state.intro) ? (
                  <p key={section} className="whitespace-pre-line text-muted">
                    {pick(state.intro)}
                  </p>
                ) : section === "benefits" && state.benefits.length ? (
                  <ul key={section} className="grid gap-2 sm:grid-cols-2">
                    {state.benefits.map((b, i) => (
                      <li key={i} className="rounded-xl border border-line p-3 text-sm">
                        <span className="me-2 inline-block size-2 rounded-full" style={{ background: "var(--accent)" }} />
                        {pick(b)}
                      </li>
                    ))}
                  </ul>
                ) : section === "jobs" ? (
                  <div key={section} className="rounded-xl border border-dashed border-line p-4 text-center text-sm text-muted">
                    {t("section.jobs")}
                  </div>
                ) : section === "faq" && state.faq.length ? (
                  <dl key={section} className="flex flex-col gap-2 text-sm">
                    {state.faq.map((f, i) => (
                      <div key={i}>
                        <dt className="font-bold">{pick(f.q)}</dt>
                        <dd className="text-muted">{pick(f.a)}</dd>
                      </div>
                    ))}
                  </dl>
                ) : section === "team" && state.team.length ? (
                  <ul key={section} className="flex flex-wrap gap-3 text-sm">
                    {state.team.map((m, i) => (
                      <li key={i} className="rounded-xl bg-surface-2 px-3 py-2">
                        <span className="font-bold">{m.name}</span>
                        {pick(m.role) ? <span className="block text-xs text-muted">{pick(m.role)}</span> : null}
                      </li>
                    ))}
                  </ul>
                ) : null,
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title={t("domain")} icon={<Globe className="size-4" strokeWidth={1.75} />} />
            <CardBody className="flex flex-col gap-4 text-sm">
              {site.custom_domain ? (
                <>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-bold" dir="ltr">
                      {site.custom_domain}
                    </span>
                    <Badge tone={site.domain.status === "active" ? "success" : "copper"}>
                      {t.has(`domainStatus.${site.domain.status}`) ? t(`domainStatus.${site.domain.status}`) : site.domain.status}
                    </Badge>
                    {canPublish ? (
                      <Button variant="ghost" size="sm" className="ms-auto" onClick={disconnectDomain} loading={busy === "domain"}>
                        {t("removeDomain")}
                      </Button>
                    ) : null}
                  </div>
                  {site.domain.records?.length ? (
                    <>
                      <p className="text-muted">{t("dns")}</p>
                      <div className="overflow-x-auto rounded-xl border border-line" dir="ltr">
                        <table className="w-full font-mono text-xs">
                          <tbody className="divide-y divide-line">
                            {site.domain.records.map((r) => (
                              <tr key={`${r.type}-${r.name}`}>
                                <td className="px-3 py-2 font-bold">{r.type}</td>
                                <td className="px-3 py-2">{r.name}</td>
                                <td className="break-all px-3 py-2">{r.value}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  ) : null}
                </>
              ) : (
                <form
                  className="flex gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    void connectDomain();
                  }}
                >
                  <Input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder={t("domainHint")} aria-label={t("domain")} dir="ltr" />
                  <Button type="submit" variant="outline" loading={busy === "domain"} disabled={!domain.trim()}>
                    {t("addDomain")}
                  </Button>
                </form>
              )}
            </CardBody>
          </Card>

          <Card>
            <CardHeader title={t("versions")} icon={<History className="size-4" strokeWidth={1.75} />} />
            {site.versions.length === 0 ? (
              <CardBody className="text-sm text-muted">{t("noVersions")}</CardBody>
            ) : (
              <ul className="divide-y divide-line text-sm">
                {[...site.versions].reverse().map((v) => (
                  <li key={v.version} className="flex items-center gap-3 px-5 py-3">
                    <span className="font-bold">{t("version", { version: v.version })}</span>
                    {v.rollback_of ? <Badge tone="neutral">{t("rollbackOf", { version: v.rollback_of })}</Badge> : null}
                    {v.version === site.published_version ? <Badge tone="success">✓</Badge> : null}
                    <span className="text-xs text-muted">{formatDateTime(v.at, appLocale)}</span>
                    {canPublish && v.version !== site.published_version ? (
                      <Button variant="ghost" size="sm" className="ms-auto" onClick={() => rollback(v.version)} loading={busy === "rollback"}>
                        {t("rollback")}
                      </Button>
                    ) : null}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
