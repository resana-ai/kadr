export const reviewPageSize = 24;
export const reviewSorts = ["oldest", "newest", "band"] as const;

export type ReviewSort = (typeof reviewSorts)[number];
export type ReviewParams = Partial<Record<"q" | "sort" | "rows_from", string | string[]>>;

function first(value?: string | string[]) {
  return Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
}

export function reviewFilters(id: string, params: ReviewParams) {
  const q = Array.from(first(params.q).trim()).slice(0, 100).join("");
  const sort = reviewSorts.find((item) => item === first(params.sort)) ?? "oldest";
  const raw = first(params.rows_from);
  const position = /^[1-9]\d*$/.test(raw) ? Number(raw) : 1;
  const start = Number.isSafeInteger(position) ? position : 1;
  const path = `/jobs/${encodeURIComponent(id)}/review`;
  const apiQuery = new URLSearchParams({
    job_id: id,
    limit: String(reviewPageSize),
    sort,
    rows_from: String(start),
  });
  if (q) apiQuery.set("q", q);

  function href(options: { sort?: ReviewSort; start?: number; clear?: boolean } = {}) {
    const query = new URLSearchParams();
    const order = options.sort ?? sort;
    if (order !== "oldest") query.set("sort", order);
    if (q && !options.clear) query.set("q", q);
    if (options.start && options.start > 1) query.set("rows_from", String(options.start));
    return query.size ? `${path}?${query}` : path;
  }

  return { q, sort, start, href, apiQuery };
}

export function reviewPrevious(start: number, total: number) {
  if (start <= 1) return null;
  const lastPage = 1 + Math.floor(Math.max(0, total - 1) / reviewPageSize) * reviewPageSize;
  return Math.max(1, Math.min(lastPage, start - reviewPageSize));
}

