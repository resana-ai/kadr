import { expect, it } from "vitest";
import { applicationPlan, prioritize, summary } from "@/lib/work-plan";

const active = {
  id: "app/1",
  status: "active",
  display_name: "نام خصوصی",
  source: { type: "transfer", channel: "fori", posting_id: null },
  job_id: "job1",
  job_title: "Barista",
  sla_breached: false,
  owner_id: "owner",
  needs_review: false,
  days_in_stage: 1,
};

it("only includes open applications and links to the authenticated pipeline", () => {
  const plan = applicationPlan([active, { ...active, status: "rejected" }]);
  expect(plan).toHaveLength(1);
  expect(plan[0]?.href).toEqual("/jobs/job1/pipeline?app=app%2F1");
  expect(plan[0]?.action[0]).toEqual("Review referral");
});

it("prioritizes a missed stage target, flags and a full week without a move", () => {
  const plan = prioritize(
    applicationPlan([
      active,
      { ...active, days_in_stage: 7 },
      { ...active, needs_review: true, days_in_stage: 10 },
      { ...active, sla_breached: true, days_in_stage: 3 },
    ]),
  );
  expect(plan.map((row) => row.action[0])).toEqual([
    "Review flags",
    "Follow up",
    "Review missed deadline",
    "Review referral",
  ]);
  expect(plan.filter((row) => row.urgent)).toHaveLength(3);
});

it("shares only aggregate action counts, in both languages", () => {
  const rows = applicationPlan([active, active]);
  for (const fa of [false, true]) {
    const output = summary(rows, fa);
    expect(output.split("\n")).toHaveLength(1);
    expect(output).toBe(rows[0]?.action[fa ? 1 : 0] + " · " + (fa ? "۲" : "2"));
    expect(output).not.toContain("نام خصوصی");
    expect(output).not.toContain(rows[0]?.id);
  }
});
