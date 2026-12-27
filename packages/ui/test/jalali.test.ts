import { formatToman, jalaliMonthLength, jalaliToGregorian, toJalali } from "../src/jalali";

describe("jalali", () => {
  it("converts known dates both ways", () => {
    expect(toJalali(new Date("2026-10-02T12:00:00Z"))).toEqual({ jy: 1405, jm: 7, jd: 10 });
    expect(toJalali(new Date("2026-03-21T12:00:00Z"))).toEqual({ jy: 1405, jm: 1, jd: 1 });
    expect(jalaliToGregorian(1405, 7, 10)).toEqual({ gy: 2026, gm: 10, gd: 2 });
    expect(jalaliToGregorian(1403, 12, 30)).toEqual({ gy: 2025, gm: 3, gd: 20 });
  });

  it("knows month lengths and leap esfand", () => {
    expect(jalaliMonthLength(1405, 1)).toBe(31);
    expect(jalaliMonthLength(1405, 8)).toBe(30);
    expect(jalaliMonthLength(1403, 12)).toBe(30);
    expect(jalaliMonthLength(1404, 12)).toBe(29);
  });

  it("formats rial amounts as toman", () => {
    expect(formatToman(850_000_000, "en")).toBe("85M toman");
    expect(formatToman(50_000, "en")).toBe("5,000 toman");
  });
});
