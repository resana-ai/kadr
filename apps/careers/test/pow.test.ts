import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import { leadingZeroBits, sha256, solve, toHex } from "@/lib/pow";

const encoder = new TextEncoder();

describe("sha256", () => {
  it.each(["", "abc", "kadr", "a".repeat(55), "a".repeat(56), "a".repeat(64), "ترجمه‌ی فارسی", "x".repeat(1000)])(
    "matches node crypto for %j",
    (input) => {
      expect(toHex(sha256(encoder.encode(input)))).toBe(createHash("sha256").update(input).digest("hex"));
    },
  );
});

describe("leadingZeroBits", () => {
  it("counts zero bits across bytes", () => {
    expect(leadingZeroBits(new Uint8Array([0x00, 0x00, 0x0f]))).toBe(20);
    expect(leadingZeroBits(new Uint8Array([0x80]))).toBe(0);
    expect(leadingZeroBits(new Uint8Array([0x01]))).toBe(7);
  });
});

describe("solve", () => {
  it("finds a counter whose digest meets the difficulty", () => {
    const token = "challenge-token";
    const counter = solve(token, 12);
    expect(counter).not.toBeNull();
    const digest = createHash("sha256").update(`${token}:${counter}`).digest();
    expect(leadingZeroBits(new Uint8Array(digest))).toBeGreaterThanOrEqual(12);
  });

  it("gives up after the limit", () => {
    expect(solve("challenge-token", 64, 10)).toBeNull();
  });
});
