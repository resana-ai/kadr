import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { describe, expect, it, vi } from "vitest";
import { JobPicker } from "@/components/job-picker";
import en from "@/i18n/messages/en.json";

const jobs = Array.from({ length: 140 }, (_, n) => ({ id: `job_${n}`, title: `Role ${n}`, status: "open" }));
const api = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/browser", () => ({ api }));
api.mockImplementation(async (path: string) => {
  const query = new URL(path, "https://test.invalid").searchParams;
  const found = jobs.filter((job) => job.title.includes(query.get("q") ?? ""));
  const start = Number(query.get("cursor"));
  const end = start + Number(query.get("limit"));
  return { items: found.slice(start, end), total: found.length, next_cursor: end < found.length ? String(end) : null };
});

describe("JobPicker", () => {
  it("finds a job behind the first hundred in the database and hands it over", async () => {
    const onPick = vi.fn();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <NextIntlClientProvider locale="en" messages={en}>
          <JobPicker label="Job" placeholder="Choose a job" without="job_1" onPick={onPick} />
        </NextIntlClientProvider>
      </QueryClientProvider>,
    );
    const box = screen.getByRole("combobox", { name: "Job" });
    fireEvent.focus(box);
    await screen.findByText("19 of 139. Type to find the others.");
    expect(screen.queryByText("Role 1")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Show more results" }));
    await screen.findByText("39 of 139. Type to find the others.");
    fireEvent.change(box, { target: { value: "Role 139" } });
    await waitFor(() => expect(api).toHaveBeenLastCalledWith("/v1/jobs?status=active&limit=20&q=Role+139"));
    fireEvent.click(await screen.findByRole("option", { name: /Role 139/ }));
    expect(onPick).toHaveBeenCalledWith(expect.objectContaining({ id: "job_139", label: "Role 139" }));
  });

  it("waits for the excluded role before subtracting it from the count", async () => {
    render(
      <NextIntlClientProvider locale="en" messages={en}>
        <JobPicker label="Job" placeholder="Choose a job" without="job_38" />
      </NextIntlClientProvider>,
    );
    const box = screen.getByRole("combobox", { name: "Job" });
    fireEvent.focus(box);
    await screen.findByText("20 results shown");
    fireEvent.click(screen.getByRole("button", { name: "Show more results" }));
    await screen.findByText("39 of 139. Type to find the others.");
    expect(screen.queryByText("Role 38")).toBeNull();
    fireEvent.change(box, { target: { value: "Role 133" } });
    expect(await screen.findByRole("option", { name: /Role 133/ })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/^1 of 1\.$/);
  });
});
