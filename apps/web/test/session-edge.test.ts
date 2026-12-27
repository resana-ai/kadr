import { describe, expect, it } from "vitest";
import { decodeClaims, isFresh, oidcConfig } from "@/lib/session-edge";

function token(claims: Record<string, unknown>): string {
  const encode = (value: unknown) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return `${encode({ alg: "RS256" })}.${encode(claims)}.signature`;
}

describe("decodeClaims", () => {
  it("reads base64url claims including non-Latin names", () => {
    const claims = decodeClaims(token({ sub: "usr_1", name: "نگار احمدی", orgs: ["org_1"] }));
    expect(claims).toEqual({ sub: "usr_1", name: "نگار احمدی", orgs: ["org_1"] });
  });

  it("returns null for anything that is not a JWT", () => {
    expect(decodeClaims(undefined)).toBeNull();
    expect(decodeClaims("not-a-token")).toBeNull();
    expect(decodeClaims("a.%%%.c")).toBeNull();
  });
});

describe("isFresh", () => {
  it("treats tokens near expiry as stale", () => {
    const now = Math.floor(Date.now() / 1000);
    expect(isFresh(token({ exp: now + 600 }))).toBe(true);
    expect(isFresh(token({ exp: now + 10 }))).toBe(false);
    expect(isFresh(token({ exp: now - 10 }))).toBe(false);
    expect(isFresh(token({}))).toBe(false);
    expect(isFresh(null)).toBe(false);
  });
});

describe("oidcConfig", () => {
  it("trims trailing slashes and reads cookie security from the environment", () => {
    expect(process.env.OIDC_ISSUER).toBe("https://accounts.resana.example/");
    const cfg = oidcConfig();
    expect(cfg.issuer).toBe("https://accounts.resana.example");
    expect(cfg.internal).toBe("https://accounts.resana.example");
    expect(cfg.secure).toBe(true);
  });
});
