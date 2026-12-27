import { describe, expect, it } from "vitest";
import { payProblem, readToman, tomanWords } from "@/lib/toman";

describe("toman amounts in a form", () => {
  it("reads Persian, Arabic and Latin digits with separators", () => {
    expect(readToman("۲۵٬۰۰۰٬۰۰۰")).toBe(25_000_000);
    expect(readToman("٢٥٠٠٠٠٠٠")).toBe(25_000_000);
    expect(readToman("25,000,000")).toBe(25_000_000);
    expect(readToman("")).toBe(0);
  });

  it("says the amount in words", () => {
    expect(tomanWords(25_000_000, 35_000_000, "fa")).toBe("۲۵ تا ۳۵ میلیون تومان در ماه");
    expect(tomanWords(25, 0, "fa")).toBe("از ۲۵ تومان در ماه");
    expect(tomanWords(0, 35_000_000, "en")).toBe("up to 35 million toman a month");
    expect(tomanWords(900_000, 1_200_000, "en")).toBe("900 thousand to 1.2 million toman a month");
  });

  it("warns about an unlikely amount", () => {
    expect(payProblem(25, 35)).toBe("low");
    expect(payProblem(250_000_000, 0)).toBe("high");
    expect(payProblem(35_000_000, 25_000_000)).toBe("order");
    expect(payProblem(25_000_000, 0)).toBeNull();
    expect(payProblem(0, 0)).toBeNull();
  });
});
