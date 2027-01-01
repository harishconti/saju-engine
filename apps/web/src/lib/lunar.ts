import { LUNAR_FIRST_YEAR, LUNAR_YEARS } from "./lunar-data";

/**
 * Korean lunar (음력) birthdays to solar dates.
 *
 * The engine reads solar dates only. Many people over about fifty, in Korea above all, know only their
 * lunar birthday, and typing it as a solar date gives a chart for a different day. The conversion runs
 * in the form, so what is stored, shown and sent is always the solar date.
 */

interface LunarYear {
  /** Solar date of lunar new year, as UTC milliseconds. */
  start: number;
  /** The month repeated as a leap month (윤달), or 0. */
  leapMonth: number;
  /** Days in each lunar month in order, the leap month right after the month it repeats. */
  lengths: number[];
}

const DAY_MS = 86_400_000;

function lunarYear(year: number): LunarYear | null {
  const entry = LUNAR_YEARS[year - LUNAR_FIRST_YEAR];
  if (!entry) return null;
  return {
    start: Date.UTC(year, Number(entry.slice(0, 2)) - 1, Number(entry.slice(2, 4))),
    leapMonth: Number(entry.slice(4, 6)),
    lengths: [...entry.slice(6)].map((bit) => (bit === "1" ? 30 : 29)),
  };
}

/** The month that is repeated in this lunar year, or 0 when none is. */
export function leapMonthOf(year: number): number {
  return lunarYear(year)?.leapMonth ?? 0;
}

export type LunarResult = { ok: true; iso: string } | { ok: false; error: string };

export function lunarToSolar(year: number, month: number, day: number, leap = false): LunarResult {
  const info = lunarYear(year);
  if (!info) {
    return { ok: false, error: `We can read lunar birthdays from ${LUNAR_FIRST_YEAR} onward.` };
  }
  if (!Number.isInteger(month) || month < 1 || month > 12) {
    return { ok: false, error: "That lunar month doesn't exist. Check the day and month." };
  }
  if (leap && info.leapMonth !== month) {
    return { ok: false, error: `Lunar ${year} has no leap month ${month}.` };
  }
  const afterLeap = info.leapMonth > 0 && (month > info.leapMonth || leap);
  const index = month - 1 + (afterLeap ? 1 : 0);
  const length = info.lengths[index];
  if (!Number.isInteger(day) || day < 1 || day > length) {
    return { ok: false, error: `That lunar month has ${length} days. Check the day and month.` };
  }
  const before = info.lengths.slice(0, index).reduce((sum, n) => sum + n, 0);
  return { ok: true, iso: new Date(info.start + (before + day - 1) * DAY_MS).toISOString().slice(0, 10) };
}
