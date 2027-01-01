export type HistoryParams = Record<string, string | string[] | undefined>;
type Section = "imports" | "offers";
export const OFFER_GROUPS = {
  open: "draft,pending_approval,approved,sent",
  closed: "accepted,declined,expired,withdrawn",
  all: "",
};

function field(params: HistoryParams, key: string) {
  const value = params[key];
  return typeof value === "string" ? value.trim() : "";
}

function validTime(value: string | null | undefined) {
  if (!value || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(value)) return "";
  const instant = new Date(value);
  return Number.isFinite(instant.valueOf()) && instant.toISOString().slice(0, 19) === value.slice(0, 19)
    && instant.getUTCFullYear() > 0 ? value : "";
}

export function historySearch(section: Section, params: HistoryParams) {
  const raw = field(params, "q");
  const pageNumber = field(params, "page");
  const group = field(params, "show");
  const status = field(params, "status");
  const cutoff = field(params, "through");
  const through = validTime(cutoff);
  const file = field(params, "file_type");
  const q = raw.length <= 120 ? raw : "";
  const limit = section === "offers" ? 25 : 10;
  const page = /^[1-9]\d{0,7}$/.test(pageNumber) && (Number(pageNumber) - 1) * limit <= 999999999
    ? Number(pageNumber)
    : 1;
  const show = group === "closed" || group === "all" ? group : "open";
  const phase = ["active", "complete", "attention"].includes(status) ? status : "";
  const type = file === "csv" || file === "zip" ? file : "";
  const repeated = ["q", "page", "through", ...(section === "offers" ? ["show"] : ["file_type", "status"])]
    .some((key) => Array.isArray(params[key]));
  const invalid = repeated || cutoff !== through || raw !== q || Boolean(pageNumber && String(page) !== pageNumber)
    || (section === "offers" ? Boolean(group && group !== show) : file !== type || status !== phase);

  const web = new URLSearchParams();
  if (q) web.set("q", q);
  if (section === "offers") {
    if (show !== "open") web.set("show", show);
  } else {
    if (phase) web.set("status", phase);
    if (type) web.set("file_type", type);
  }

  const server = new URLSearchParams(web);
  server.delete("show");
  if (through) server.set("through", through);
  if (section === "offers" && OFFER_GROUPS[show]) server.set("status", OFFER_GROUPS[show]);
  server.set("limit", String(limit));
  if (page > 1) server.set("cursor", String((page - 1) * limit));

  function href(
    next: number, path = "/" + section, tab?: keyof typeof OFFER_GROUPS,
    anchor?: string | null,
  ) {
    const query = new URLSearchParams(web);
    const bound = through || (page === 1 ? validTime(anchor) : "");
    if (!tab && anchor !== null && bound) query.set("through", bound);
    if (next > 1) query.set("page", String(next));
    if (section === "offers" && tab) {
      if (tab === "open") query.delete("show");
      else query.set("show", tab);
    }
    return path + (query.size ? "?" + query.toString() : "");
  }

  const filtered = Boolean(q || (section === "imports" && (phase || type)));
  return {
    section, invalid, page, limit, q, show, phase, type, through, href,
    filtered,
    pristine: !filtered && !invalid && !through && page === 1,
    api: "/v1/" + section + "?" + server.toString(),
  };
}

export type HistorySearch = ReturnType<typeof historySearch>;
