import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { CanCreateJob, MeProvider } from "@/components/me-context";
import type { Me } from "@/lib/types";

const account: Me = {
  user: { id: "a", name: "Reviewer", actor_type: "person" },
  org: { id: "first", name: "Employer", slug: "first", plan: "free", logo_url: null, verified: true },
  role: "recruiter",
  capabilities: { "candidate.resume.view": "assigned", "job.read": "team" },
  settings: {},
  org_settings: {},
  careers_slug: null,
  plan: null,
};

const phrase = ["palette-candidates", "Orchid"];

function PrivateResult() {
  const client = useQueryClient();
  return (
    <button onClick={() => client.setQueryData(phrase, "restricted candidate")}>
      {client.getQueryData<string>(phrase) ?? "empty"}
    </button>
  );
}

it("separates search results when the person, employer, permissions or role changes", () => {
  const outside = new QueryClient();
  const tree = (me: Me) => (
    <QueryClientProvider client={outside}>
      <MeProvider me={me}>
        <PrivateResult />
      </MeProvider>
    </QueryClientProvider>
  );
  const { rerender } = render(tree(account));
  const changes: Me[] = [
    { ...account, user: { ...account.user, id: "b" } },
    { ...account, org: { ...account.org, id: "second" } },
    { ...account, role: "viewer" },
    { ...account, capabilities: { "candidate.resume.view": "none", "job.read": "team" } },
    { ...account, user: { ...account.user, actor_type: "agent" } },
  ];
  for (const change of changes) {
    rerender(tree(account));
    fireEvent.click(screen.getByRole("button"));
    rerender(tree({ ...account, capabilities: { "job.read": "team", "candidate.resume.view": "assigned" } }));
    expect(screen.getByRole("button").textContent).toBe("restricted candidate");
    rerender(tree(change));
    expect(screen.getByRole("button").textContent).toBe("empty");
  }
  expect(outside.getQueryData(phrase)).toBeUndefined();
});


it("hides the posting action on permission loss and when permissions are unavailable", () => {
  const tree = (capabilities: Me["capabilities"]) => (
    <MeProvider me={{ ...account, capabilities }}>
      <CanCreateJob><span>Create</span></CanCreateJob>
    </MeProvider>
  );
  const { rerender } = render(tree({ "job.create_draft": "all" }));
  expect(screen.getByText("Create")).toBeTruthy();
  rerender(tree({ "job.create_draft": "none" }));
  expect(screen.queryByText("Create")).toBeNull();
  rerender(tree({}));
  expect(screen.queryByText("Create")).toBeNull();
});
