import { describe, expect, it } from "vitest";
import { clamp, initials, percent, plural } from "@/lib/format";

describe("format helpers", () => {
  it("builds initials from the first two names", () => {
    expect(initials("Sara Rezaei")).toBe("SR");
    expect(initials("  Ali   Reza Mohammadi ")).toBe("AR");
    expect(initials("نگار احمدی")).toBe("نا");
    expect(initials("")).toBe("");
  });

  it("computes safe percentages and bounds", () => {
    expect(percent(1, 3)).toBe(33);
    expect(percent(5, 0)).toBe(0);
    expect(clamp(12, 0, 10)).toBe(10);
    expect(clamp(-1, 0, 10)).toBe(0);
    expect(plural(1, "job", "jobs")).toBe("job");
    expect(plural(2, "job", "jobs")).toBe("jobs");
  });
});
