import { describe, expect, it } from "vitest";
import { reviewFilters, reviewPrevious } from "../src/lib/review-filters";

describe("screening review navigation", () => {
  it("preserves the language-independent filter and returns to the prior page", () => {
    const page = reviewFilters("job_1", { q: "  کاندید ۲۵  ", sort: "newest", rows_from: "25" });
    expect(page.start).toBe(25);
    expect(page.apiQuery.get("q")).toBe("کاندید ۲۵");
    expect(page.apiQuery.get("rows_from")).toBe("25");
    expect(page.apiQuery.get("job_id")).toBe("job_1");
    const previous = new URL(page.href({ start: 1 }), "http://localhost");
    expect(previous.searchParams.get("q")).toBe("کاندید ۲۵");
    expect(previous.searchParams.get("sort")).toBe("newest");
    expect(previous.searchParams.has("rows_from")).toBe(false);
    expect(page.href({ clear: true })).toBe("/jobs/job_1/review?sort=newest");
    const reordered = new URL(page.href({ sort: "band" }), "http://localhost");
    expect(reordered.searchParams.get("q")).toBe("کاندید ۲۵");
    expect(reordered.searchParams.has("rows_from")).toBe(false);
  });

  it("does not accept a search term as an extra filter", () => {
    const page = reviewFilters("job_2", { q: ["A&B?sort=newest", "ignored"], sort: "invalid", rows_from: "01" });
    expect(page.start).toBe(1);
    expect(page.sort).toBe("oldest");
    const next = new URL(page.href({ start: 25 }), "http://localhost");
    expect(next.searchParams.get("q")).toBe("A&B?sort=newest");
    expect(next.searchParams.get("rows_from")).toBe("25");
    expect(next.searchParams.has("sort")).toBe(false);
    expect(reviewFilters("job", { rows_from: "9007199254740993" }).start).toBe(1);
  });

  it("makes the last remaining results reachable when a page empties", () => {
    expect(reviewPrevious(49, 47)).toBe(25);
    expect(reviewPrevious(25, 24)).toBe(1);
    expect(reviewPrevious(5000, 32)).toBe(25);
    expect(reviewPrevious(49, 0)).toBe(1);
    expect(reviewPrevious(1, 120)).toBeNull();
  });
});

