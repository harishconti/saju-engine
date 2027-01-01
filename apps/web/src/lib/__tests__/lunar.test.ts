import { describe, expect, it } from "vitest";
import { leapMonthOf, lunarToSolar } from "../lunar";
import { LUNAR_FIRST_YEAR, LUNAR_YEARS } from "../lunar-data";
import { parseTypedBirthDate, parseTypedLunarBirthDate } from "../birth-date";

const DAY = 86_400_000;
const solar = (y: number, m: number, d: number, leap = false) => {
  const r = lunarToSolar(y, m, d, leap);
  return r.ok ? r.iso : r.error;
};

describe("Korean lunar dates", () => {
  it.each([
    [1990, 1, 1, false, "1990-01-27"], // Seollal
    [2024, 8, 15, false, "2024-09-17"], // Chuseok
    [2025, 8, 15, false, "2025-10-06"], // Chuseok, after that year's leap 6th month
    [2023, 2, 1, false, "2023-02-20"],
    [2023, 2, 1, true, "2023-03-22"], // leap 2nd month
    [2017, 2, 1, false, "2017-02-26"], // new moon at 23:58 in Seoul
    [1989, 12, 30, false, "1990-01-26"], // the last day of a lunar year falls in the next solar year
  ])("reads %i-%i-%i (leap: %s) as %s", (y, m, d, leap, want) => {
    expect(solar(y, m, d, leap)).toBe(want);
  });

  it("has months that add up to the next lunar new year, every year", () => {
    for (let y = LUNAR_FIRST_YEAR; y < LUNAR_FIRST_YEAR + LUNAR_YEARS.length - 1; y++) {
      const lengths = [...LUNAR_YEARS[y - LUNAR_FIRST_YEAR].slice(6)];
      expect(lengths.length, String(y)).toBe(leapMonthOf(y) ? 13 : 12);
      const days = lengths.reduce((sum, bit) => sum + (bit === "1" ? 30 : 29), 0);
      expect(Date.parse(solar(y + 1, 1, 1)) - Date.parse(solar(y, 1, 1)), String(y)).toBe(days * DAY);
    }
  });

  it("refuses dates that do not exist, and says why", () => {
    expect(solar(1990, 2, 31)).toMatch(/That lunar month has (29|30) days/);
    expect(solar(1990, 13, 1)).toMatch(/doesn't exist/);
    expect(solar(1990, 3, 1, true)).toBe("Lunar 1990 has no leap month 3.");
    expect(solar(1899, 1, 1)).toMatch(/from 1900/);
  });

  it("accepts a 30 February only as a lunar date", () => {
    expect(parseTypedBirthDate("30/02/1991").ok).toBe(false);
    const year = Array.from({ length: 60 }, (_, i) => 1950 + i).find((y) => lunarToSolar(y, 2, 30).ok);
    expect(parseTypedLunarBirthDate(`30/02/${year}`, false).ok).toBe(true);
  });
});
