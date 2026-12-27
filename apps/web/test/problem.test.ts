import { describe, expect, it } from "vitest";
import { ApiError, toProblem } from "@/lib/api/problem";

describe("problem details", () => {
  it("keeps the code and status from a problem+json body", async () => {
    const res = new Response(JSON.stringify({ title: "Conflict", detail: "The job changed", code: "KADR_VERSION_CONFLICT" }), {
      status: 412,
      headers: { "Content-Type": "application/problem+json" },
    });
    const error = new ApiError(await toProblem(res));
    expect(error.status).toBe(412);
    expect(error.code).toBe("KADR_VERSION_CONFLICT");
    expect(error.message).toBe("The job changed");
  });

  it("falls back to the status text for non-JSON bodies", async () => {
    const problem = await toProblem(new Response("gateway down", { status: 502, statusText: "Bad Gateway" }));
    expect(problem).toEqual({ status: 502, title: "Bad Gateway" });
    expect(new ApiError({ status: 500 }).message).toBe("request failed with 500");
  });
});
