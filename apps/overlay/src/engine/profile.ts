import { clip, emailsIn, looksLikeName, phonesIn } from "../shared/text";
import type { Experience, Profile } from "../shared/types";
import { visible } from "./fields";

type Json = Record<string, unknown>;

function text(el: Element | null | undefined): string {
  return (el?.textContent ?? "").replace(/\s+/g, " ").trim();
}

function first(doc: ParentNode, selectors: string[]): string {
  for (const selector of selectors) {
    for (const el of doc.querySelectorAll(selector)) {
      const value = text(el);
      if (value) return value;
    }
  }
  return "";
}

function meta(doc: Document, name: string): string {
  const el = doc.querySelector(`meta[property="${name}"],meta[name="${name}"]`);
  return (el?.getAttribute("content") ?? "").trim();
}

function people(doc: Document): Json[] {
  const found: Json[] = [];
  const visit = (node: unknown) => {
    if (Array.isArray(node)) node.forEach(visit);
    else if (node && typeof node === "object") {
      const item = node as Json;
      const type = item["@type"];
      if (type === "Person" || (Array.isArray(type) && type.includes("Person"))) found.push(item);
      if (item["@graph"]) visit(item["@graph"]);
      if (item.mainEntity) visit(item.mainEntity);
    }
  };
  for (const script of doc.querySelectorAll('script[type="application/ld+json"]')) {
    try {
      visit(JSON.parse(script.textContent ?? ""));
    } catch {
      continue;
    }
  }
  return found;
}

function str(value: unknown): string {
  return typeof value === "string" ? value.replace(/\s+/g, " ").trim() : "";
}

function list(value: unknown): unknown[] {
  return Array.isArray(value) ? value : value === undefined || value === null ? [] : [value];
}

function named(value: unknown): string {
  return typeof value === "string" ? str(value) : str((value as Json | null)?.name);
}

function fromJsonLd(person: Json): Partial<Profile> {
  const address = person.address as Json | undefined;
  const experience: Experience[] = [];
  for (const job of list(person.worksFor)) {
    const company = named(job);
    if (company) experience.push({ title: str(person.jobTitle) || "", company });
  }
  return {
    name: str(person.name),
    headline: list(person.jobTitle).map(str).filter(Boolean)[0] ?? "",
    location: str(address?.addressLocality) || named(person.homeLocation),
    summary: str(person.description),
    links: [...list(person.sameAs), person.url].map(str).filter((url) => /^https?:\/\//.test(url)),
    skills: list(person.knowsAbout).map(named).filter(Boolean),
    experience,
    avatar: typeof person.image === "string" ? person.image : str((person.image as Json | undefined)?.contentUrl),
    emails: str(person.email) ? [str(person.email).replace(/^mailto:/, "")] : [],
  };
}

function github(doc: Document): Partial<Profile> {
  const card = doc.querySelector(".vcard-names, [itemtype='http://schema.org/Person']")?.closest("div[itemscope], .js-profile-editable-replace, main") ?? doc;
  const login = first(card, [".p-nickname", "[itemprop='additionalName']"]);
  const skills = new Set<string>();
  for (const el of doc.querySelectorAll("[itemprop='programmingLanguage']")) {
    const value = text(el);
    if (value) skills.add(value);
  }
  const links = [...card.querySelectorAll<HTMLAnchorElement>("[itemprop='url'] a, a[rel~='me'], [itemprop='social'] a")]
    .map((a) => a.href)
    .filter((href) => /^https?:\/\//.test(href));
  const company = first(card, [".p-org", "[itemprop='worksFor']"]);
  return {
    name: first(card, [".p-name", "[itemprop='name']"]) || login,
    headline: first(card, [".p-note", "[data-bio-text]", ".user-profile-bio"]),
    location: first(card, [".p-label", "[itemprop='homeLocation']"]),
    links: login ? [`https://github.com/${login}`, ...links] : links,
    skills: [...skills],
    experience: company ? [{ title: "", company: company.replace(/^@/, "") }] : [],
    emails: [...card.querySelectorAll<HTMLAnchorElement>("[itemprop='email'] a, a.u-email")].map((a) => text(a)).filter(Boolean),
    avatar: doc.querySelector<HTMLImageElement>("img.avatar-user, img[itemprop='image']")?.src,
  };
}

function section(doc: Document, anchor: string): Element | null {
  return doc.getElementById(anchor)?.closest("section") ?? doc.querySelector(`section[data-section='${anchor}']`);
}

function seen(el: Element): string {
  return text(el.querySelector("[aria-hidden='true']") ?? el);
}

function linkedin(doc: Document): Partial<Profile> {
  const main = doc.querySelector("main") ?? doc;
  const experience: Experience[] = [];
  for (const item of section(doc, "experience")?.querySelectorAll("li.artdeco-list__item, li.experience-item, ul > li") ?? []) {
    const lines = [...item.querySelectorAll("span[aria-hidden='true'], h3, h4, .experience-item__title, .experience-item__subtitle")]
      .map((el) => text(el))
      .filter(Boolean);
    const title = lines[0];
    if (!title || experience.some((known) => known.title === title && known.company === lines[1])) continue;
    const period = lines.find((line) => /\d{4}|present|اکنون/i.test(line));
    const [from, to] = (period ?? "").split(/\s[-–]\s/);
    experience.push({ title, company: lines[1]?.split(" · ")[0], from: from?.trim() || undefined, to: to?.split(" · ")[0]?.trim() || undefined });
    if (experience.length >= 8) break;
  }
  const skills = [...(section(doc, "skills")?.querySelectorAll("li") ?? [])]
    .map((item) => seen(item.querySelector("a, span") ?? item))
    .filter((value) => value && value.length < 60);
  return {
    name: first(main, ["h1"]),
    headline: first(main, [".text-body-medium.break-words", ".top-card-layout__headline", "[data-generated-suggestion-target]"]),
    location: first(main, [".text-body-small.inline.t-black--light.break-words", ".top-card__subline-item", ".top-card-layout__first-subline > span"]),
    summary: text(section(doc, "about")?.querySelector(".inline-show-more-text, .core-section-container__content, p")),
    experience,
    skills: [...new Set(skills)].slice(0, 30),
    avatar: main.querySelector<HTMLImageElement>("img.pv-top-card-profile-picture__image, img.top-card__profile-image, img.profile-photo-edit__preview")?.src,
  };
}

function generic(doc: Document): Partial<Profile> {
  const heading = [...doc.querySelectorAll("h1")].map((el) => text(el)).find(looksLikeName);
  const title = meta(doc, "og:title").split(/\s[|\-–·]\s/)[0] ?? "";
  const main = doc.querySelector("main, article, [role='main']") ?? doc.body;
  const body = [...(main?.querySelectorAll("p, li, dd, span, a") ?? [])]
    .filter((el) => visible(el))
    .map((el) => text(el))
    .join(" ")
    .slice(0, 20_000);
  return {
    name: heading || (looksLikeName(title) ? title : ""),
    headline: meta(doc, "og:description") || meta(doc, "description"),
    emails: [
      ...[...doc.querySelectorAll<HTMLAnchorElement>("a[href^='mailto:']")].map((a) => a.href.replace(/^mailto:/, "").split("?")[0] ?? ""),
      ...emailsIn(body),
    ],
    phones: [
      ...[...doc.querySelectorAll<HTMLAnchorElement>("a[href^='tel:']")].flatMap((a) => phonesIn(a.href.replace(/^tel:/, ""))),
      ...phonesIn(body),
    ],
    avatar: meta(doc, "og:image") || undefined,
  };
}

function xProfile(doc: Document, url: string): Profile | null {
  if (!looksLikeProfile(doc, "x", url)) return null;
  const handle = new URL(url).pathname.split("/")[1] ?? "";
  if (!/^[A-Za-z0-9_]{1,15}$/.test(handle)) return null;
  const main = doc.querySelector("main [data-testid='primaryColumn']") ?? doc.querySelector("main");
  const heading = main?.querySelector("[data-testid='UserName']");
  if (!main || !heading) return null;
  const spans = [...heading.querySelectorAll("span")].map(text);
  if (!spans.some((item) => item.toLowerCase() === "@" + handle.toLowerCase())) return null;
  const name = spans.find(looksLikeName);
  if (!name) return null;
  const bio = first(main, ["[data-testid='UserDescription']"]);
  const canonical = "https://x.com/" + handle;
  return {
    name,
    headline: bio ? clip(bio, 220) : undefined,
    location: first(main, ["[data-testid='UserLocation']"]) || undefined,
    emails: emailsIn(bio),
    phones: phonesIn(bio),
    links: [canonical],
    skills: [],
    experience: [],
    source: { provider: "x", url: canonical },
  };
}

export function extractProfile(doc: Document, provider: string, url: string): Profile | null {
  if (provider === "x") return xProfile(doc, url);
  const layers: Partial<Profile>[] = [];
  if (provider === "github") layers.push(github(doc));
  if (provider === "linkedin") layers.push(linkedin(doc));
  for (const person of people(doc)) layers.push(fromJsonLd(person));
  layers.push(generic(doc));

  const pickText = (key: "name" | "headline" | "location" | "summary" | "avatar") =>
    layers.map((layer) => layer[key]).find((value): value is string => Boolean(value)) ?? "";
  const merge = (key: "emails" | "phones" | "links" | "skills") => [
    ...new Set(layers.flatMap((layer) => layer[key] ?? []).map((value) => value.trim()).filter(Boolean)),
  ];
  const name = pickText("name");
  if (!name || !looksLikeName(name)) return null;
  const experience = layers.find((layer) => layer.experience?.length)?.experience ?? [];
  const headline = pickText("headline");
  return {
    name,
    headline: headline ? clip(headline, 220) : undefined,
    location: pickText("location") || undefined,
    summary: pickText("summary") ? clip(pickText("summary"), 1500) : undefined,
    emails: merge("emails").filter((email) => !/noreply|no-reply|example\.com$/.test(email)).slice(0, 5),
    phones: merge("phones").slice(0, 5),
    links: merge("links").slice(0, 10),
    skills: merge("skills").slice(0, 30),
    experience: experience.filter((item) => item.title || item.company),
    avatar: pickText("avatar") || undefined,
    source: { provider, url: url.split("#")[0]?.split("?")[0] ?? url },
  };
}

export function looksLikeProfile(doc: Document, provider: string, url: string): boolean {
  const path = new URL(url, "https://x.invalid").pathname;
  if (provider === "x") return /^\/[A-Za-z0-9_]{1,15}\/?$/.test(path) && Boolean(doc.querySelector("main [data-testid='UserName']"));
  if (provider === "linkedin") return /^\/in\/[^/]+\/?$/.test(path);
  if (provider === "github") {
    return /^\/[A-Za-z0-9-]+\/?$/.test(path) && doc.querySelector(".vcard-names, [itemtype='http://schema.org/Person'], .p-nickname") !== null;
  }
  if (provider === "quera") return /^\/profile\//.test(path);
  if (provider === "instagram") return false;
  return people(doc).length > 0;
}
