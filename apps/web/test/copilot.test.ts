import { menuLinks } from "@/lib/copilot-launcher";
import { afterEach, describe, expect, it, vi } from "vitest";
import { COPILOT_SUGGESTIONS, copilotUrl, suggestionsFor } from "@/lib/copilot";

describe("copilot", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
  });

  it("is off outside the Resana Hire Stack", () => {
    vi.stubEnv("RESANA_COPILOT_URL", "");
    expect(copilotUrl()).toBeNull();
  });

  it("ignores an address that is not http(s)", () => {
    vi.stubEnv("RESANA_COPILOT_URL", "javascript:alert(1)");
    expect(copilotUrl()).toBeNull();
  });

  it("returns Core's copilot address on the stack", () => {
    vi.stubEnv("RESANA_COPILOT_URL", "https://core.example.com/copilot");
    expect(copilotUrl()).toBe("https://core.example.com/copilot");
  });

  it("only retains the verified workspace context in command links", () => {
    const core = "https://core.example/copilot?org=org_06H5K1P585V259SWNFDK6AWE3R";
    expect(menuLinks(core + "&goal=private#name=hello", "fa")[0]?.href).toBe(
      core + "&lang=fa&playbook=pipeline_insights&days=30",
    );
  });
  it("offers questions that fit the page: a pipeline, the job list, reports", () => {
    expect(suggestionsFor("/jobs/job_1/pipeline", "en")[0]).toMatch(/interview first/);
    expect(suggestionsFor("/jobs", "en")[0]).toMatch(/open jobs/);
    expect(suggestionsFor("/reports", "fa")[0]).toMatch(/در کدام مرحله از دست می‌روند/);
  });

  it("falls back to the general questions anywhere else", () => {
    expect(suggestionsFor("/", "en")).toEqual(COPILOT_SUGGESTIONS.en);
    expect(suggestionsFor("/settings/team", "fa")).toEqual(COPILOT_SUGGESTIONS.fa);
  });

  it("always offers three, in both languages", () => {
    for (const path of [
      "/jobs/j/compare",
      "/jobs",
      "/candidates",
      "/interviews",
      "/offers",
      "/approvals",
      "/reports",
      "/careers-builder",
      "/",
    ]) {
      expect(suggestionsFor(path, "en")).toHaveLength(3);
      expect(suggestionsFor(path, "fa")).toHaveLength(3);
    }
  });
});
