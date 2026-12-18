import { ApiError, read, siteTag } from "@/lib/api";
import { env } from "@/lib/env";
import { jobTitle, localePrefix } from "@/lib/localize";
import type { JobList, Locale } from "@/lib/types";

const LABELS: Record<Locale, { title: string; empty: string; more: string }> = {
  fa: { title: "فرصت‌های شغلی", empty: "فعلاً آگهی بازی نداریم.", more: "همه‌ی فرصت‌ها" },
  en: { title: "Open roles", empty: "No open roles right now.", more: "All roles" },
};

export async function GET(request: Request, { params }: { params: Promise<{ file: string }> }) {
  const { file } = await params;
  const match = /^([a-z0-9][a-z0-9-]{0,79})(?:\.(fa|en))?\.js$/.exec(file);
  if (!match) return new Response("// not found", { status: 404, headers: { "Content-Type": "text/javascript" } });
  const slug = match[1] as string;
  const locale = (match[2] ?? "en") as Locale;
  let list: JobList;
  try {
    list = await read<JobList>(`/sites/${slug}/jobs`, { tags: [siteTag(slug)] });
  } catch (error) {
    const status = error instanceof ApiError ? error.status : 502;
    return new Response("// unavailable", { status, headers: { "Content-Type": "text/javascript" } });
  }
  const base = `${env.publicUrl}${localePrefix(locale)}/c/${slug}`;
  const items = list.items.map((job) => ({
    title: jobTitle(job, locale),
    city: job.city ?? "",
    href: `${base}/jobs/${job.slug}`,
  }));
  const data = JSON.stringify({ items, labels: LABELS[locale], base, dir: locale === "fa" ? "rtl" : "ltr" });
  const script = `(function(){var d=${data};var s=document.currentScript;var host=document.createElement("div");host.setAttribute("data-kadr-jobs","");var root=host.attachShadow?host.attachShadow({mode:"open"}):host;var st=document.createElement("style");st.textContent=":host{all:initial}.k{font-family:inherit;direction:"+d.dir+";border:1px solid rgba(11,16,32,.12);border-radius:16px;padding:16px;background:#fff;color:#0b1020}.k h3{margin:0 0 12px;font-size:18px}.k ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}.k a{display:flex;justify-content:space-between;gap:12px;padding:10px 12px;border-radius:12px;background:#f6f4ef;color:inherit;text-decoration:none}.k a:hover{background:#ece7dc}.k small{color:#5b6275}.k .m{margin-top:12px;display:inline-block;color:#0369a1}";root.appendChild(st);var box=document.createElement("div");box.className="k";var h=document.createElement("h3");h.textContent=d.labels.title;box.appendChild(h);if(!d.items.length){var p=document.createElement("p");p.textContent=d.labels.empty;box.appendChild(p);}else{var ul=document.createElement("ul");d.items.forEach(function(j){var li=document.createElement("li");var a=document.createElement("a");a.href=j.href;a.target="_blank";a.rel="noopener";var t=document.createElement("span");t.textContent=j.title;var c=document.createElement("small");c.textContent=j.city;a.appendChild(t);a.appendChild(c);li.appendChild(a);ul.appendChild(li);});box.appendChild(ul);}var more=document.createElement("a");more.className="m";more.href=d.base;more.target="_blank";more.rel="noopener";more.textContent=d.labels.more;box.appendChild(more);root.appendChild(box);if(s&&s.parentNode){s.parentNode.insertBefore(host,s.nextSibling);}else{document.body.appendChild(host);}})();`;
  return new Response(script, {
    headers: {
      "Content-Type": "text/javascript; charset=utf-8",
      "Access-Control-Allow-Origin": "*",
      "Cross-Origin-Resource-Policy": "cross-origin",
    },
  });
}
