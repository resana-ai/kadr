import { expect, it } from "vitest";
import { inboxOffset, refine } from "@/lib/inbox-filters";
it("combines application stage, status, band and an exact tag without parameter injection", () => {
  const filters = refine({
    stage_category: "screen",
    status: "active",
    band: "B",
    tag: "  تهران & remote  ",
    cursor: "old",
    q: "s",
  });
  expect(Object.fromEntries(filters)).toEqual({
    stage_category: "screen",
    status: "active",
    band: "B",
    tag: "تهران & remote",
  });
  expect(new URLSearchParams(filters.toString()).get("tag")).toBe(
    "تهران & remote",
  );
});
it("ignores unknown choices and keeps reset empty", () => {
  expect(
    refine({
      stage_category: "other",
      status: "active,hired",
      band: "X",
      tag: " ",
    }).size,
  ).toBe(0);
  expect(refine({}).size).toBe(0);
});

it("keeps a bookmarked inbox offset but ignores malformed or oversized cursors", () => {
  expect(inboxOffset("20")).toBe(20);
  for (const raw of ["-1", "1.5", "1e4", "0", "002", "100000000000000000000", ["20"], null]) {
    expect(inboxOffset(raw)).toBe(0);
  }
});
