import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { ProductGuide } from "../src/components/product-guide";

afterEach(() => {
  history.replaceState(null, "", "/");
});

it("keeps guide search, diagram taps and accessible links on the same chapter", async () => {
  history.replaceState(null, "", "/en/guide?from=help");
  const { container } = render(
    <ProductGuide
      title="Hiring guide"
      intro="From drafting to a signed offer"
      sections={[
        ["Roles", "Write a job description", "/jobs"],
        ["Shortlist", "Review applicants", "/candidates"],
        ["Interviews", "Meet the team", "/interviews"],
        ["Offers", "Send an offer", "/offers"],
      ]}
      prefix="/en"
      fa={false}
    />,
  );
  const pin = (id: number) => container.querySelector<HTMLAnchorElement>(`a[data-pin="${id}"]`)!;
  const assertChapter = async (index: number) => {
    await waitFor(() => expect(pin(index)).toHaveAttribute("aria-current", "location"));
    expect(window.location.hash).toBe("#step-" + index);
    expect(pin(index).hash).toBe(window.location.hash);
    expect(window.location.pathname + window.location.search).toBe("/en/guide?from=help");
  };

  const station = container.querySelector<SVGGElement>('[data-part="2"][data-i]')!;
  fireEvent.pointerDown(station, { pointerType: "touch" });
  fireEvent.pointerUp(station, { pointerType: "touch" });
  await assertChapter(2);
  const search = screen.getByRole("searchbox", { name: "Search the guide" });
  fireEvent.change(search, { target: { value: "shortlist" } });
  fireEvent.keyDown(search, { key: "Enter" });
  await assertChapter(1);
  expect(pin(2)).not.toHaveAttribute("aria-current");
  fireEvent.change(search, { target: { value: "nowhere" } });
  fireEvent.keyDown(search, { key: "Enter" });
  expect(window.location.hash).toBe("#step-1");
});
