import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { assistantWorkspace, WorkspaceAssistant } from "@/components/workspace-assistant";

const base = "https://core.example.test/copilot";
const organization = "org_0123456789AB";
const href = base + "?org=org_0123456789AB&lang=fa&playbook=kadr_roles&guidance=actions";

it("links only to the configured assistant with a scoped handoff", () => {
  expect(assistantWorkspace(base, organization, "fa")).toBe(href);
  expect(assistantWorkspace(base, null, "en")).toBeNull();
  expect(assistantWorkspace(base, "org_bad/name", "fa")).toBeNull();
  expect(assistantWorkspace(base + "?goal=private", organization, "en")).toBeNull();
  expect(assistantWorkspace("http://external.example.test/copilot", organization, "fa")).toBeNull();
});

const openHelp = vi.hoisted(() => vi.fn());
vi.mock("@resana/ui/ai", () => ({ askCopilot: openHelp }));

it("opens a blank panel on the primary click, preserving modified navigation", () => {
  openHelp.mockClear();
  render(<WorkspaceAssistant lang="fa" href={href} />);
  const link = screen.getByRole("link", { name: /دستیار/ });
  expect(link.getAttribute("href")).toBe(href);
  expect(link.getAttribute("rel")).toBe("noopener noreferrer");
  expect(openHelp).not.toHaveBeenCalled();
  expect(fireEvent.click(link)).toBe(false);
  expect(openHelp).toHaveBeenCalledWith();
  expect(document.activeElement).toBe(link);
  for (const modifier of ["metaKey", "ctrlKey", "shiftKey", "altKey"]) {
    expect(fireEvent.click(link, { [modifier]: true })).toBe(true);
  }
  expect(fireEvent.click(link, { button: 1 })).toBe(true);
  expect(openHelp).toHaveBeenCalledTimes(1);
});

it("keeps an unscoped assistant in the current tab without constructing a Core link", () => {
  openHelp.mockClear();
  render(<WorkspaceAssistant lang="en" href={null} />);
  const button = screen.getByRole("button", { name: /AI assistant/ });
  expect(button.getAttribute("type")).toBe("button");
  expect(button.hasAttribute("href")).toBe(false);
  fireEvent.click(button);
  expect(document.activeElement).toBe(button);
  expect(openHelp).toHaveBeenCalledTimes(1);
  expect(openHelp).toHaveBeenCalledWith();
});
