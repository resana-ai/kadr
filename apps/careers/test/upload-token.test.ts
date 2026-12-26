import { createHmac } from "node:crypto";
import { describe, expect, it } from "vitest";
import { openUploadUrl, sealUploadUrl, verifySignature } from "@/lib/upload-token";

const SECRET = process.env.CAREERS_REVALIDATE_SECRET ?? "";

describe("sealed upload URLs", () => {
  it("round-trips URLs on an allowed origin", () => {
    const url = "http://localhost:8080/platform/v1/files/upload/abc?sig=1";
    expect(openUploadUrl(sealUploadUrl(url))).toBe(url);
  });

  it("rejects tampered tokens and foreign origins", () => {
    const sealed = sealUploadUrl("http://localhost:8080/upload");
    const [payload, signature] = sealed.split(".");
    const forged = Buffer.from("http://evil.example/upload").toString("base64url");
    expect(openUploadUrl(`${forged}.${signature}`)).toBeNull();
    expect(openUploadUrl(`${payload}.AAAA`)).toBeNull();
    expect(openUploadUrl("garbage")).toBeNull();
    expect(openUploadUrl(sealUploadUrl("http://evil.example/upload"))).toBeNull();
  });
});

describe("revalidation signatures", () => {
  it("accepts a fresh signature and rejects stale or wrong ones", () => {
    expect(SECRET.length).toBeGreaterThan(16);
    const body = JSON.stringify({ tags: ["site:diginow"] });
    const now = Date.now();
    const t = Math.floor(now / 1000);
    const v1 = createHmac("sha256", SECRET).update(`${t}.${body}`).digest("hex");
    expect(verifySignature(`t=${t},v1=${v1}`, body, now)).toBe(true);
    expect(verifySignature(`t=${t},v1=${v1}`, `${body} `, now)).toBe(false);
    expect(verifySignature(`t=${t - 600},v1=${v1}`, body, now)).toBe(false);
    expect(verifySignature(null, body, now)).toBe(false);
  });
});
