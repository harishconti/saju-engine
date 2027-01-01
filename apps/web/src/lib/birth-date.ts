/**
 * The minimum age for a Saju reading, and the date arithmetic that goes with it.
 *
 * Why one year: the year pillar, the twelve-stage (12운성) cycle and the first major-luck
 * chapter are **annual** structures. A chart for a baby is not a chart with fewer conclusions —
 * the whole vocabulary is empty, and the engine would print a confident day master, a career
 * arc and a relationship outlook for a person who has lived a few weeks. So the reading starts
 * at one year old.
 *
 * This module is deliberately free of server-only imports (the city index is a server module),
 * so the client can compute the same "latest acceptable date" the server enforces.
 */

import { lunarToSolar } from "./lunar";

/** The minimum age for a reading, in years. */
export const MIN_READING_AGE_YEARS = 1;

/** The earliest birth date the product accepts at all. */
export const EARLIEST_BIRTH_DATE = "1900-01-01";

/** Days in a given month, leap years included. */
function daysInMonth(year: number, monthIndex: number): number {
  return new Date(Date.UTC(year, monthIndex + 1, 0)).getUTCDate();
}

/**
 * The latest acceptable birth date: exactly `MIN_READING_AGE_YEARS` ago.
 *
 * UTC throughout, so the rule does not shift with the visitor's time zone, and the day is
 * clamped to the last day of the target month (29 February in a common year becomes the 28th).
 */
export function maxBirthDateISO(now: Date = new Date()): string {
  const year = now.getUTCFullYear() - MIN_READING_AGE_YEARS;
  const month = now.getUTCMonth();
  const day = Math.min(now.getUTCDate(), daysInMonth(year, month));
  return `${year}-${String(month + 1).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

/**
 * Is this birth date old enough for a reading?
 *
 * A malformed date is not "old enough" — the caller validates the shape separately, and this
 * function must not let a nonsense date through on a technicality.
 */
export function isOldEnoughForReading(birthDate: string, now: Date = new Date()): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(birthDate)) return false;
  return birthDate <= maxBirthDateISO(now);
}

/** The message shown when someone is too young for a reading. */
export function birthTooRecentMessage(): string {
  return `Readings start at ${MIN_READING_AGE_YEARS} year old — please use a birth date at least a year ago.`;
}

// ── Typing a date ────────────────────────────────────────────────────────────
//
// A native `type="date"` input cannot be typed into on many devices, and on the ones where it
// can, it silently rejects a date typed in the visitor's own order ("19/03/1993" is not
// "03/19/1993"). So the text path is ours: parse what they typed, and echo the result back so a
// misread is visible before anything is saved.

export type ParsedBirthDate =
  | { ok: true; iso: string; dayFirst: boolean }
  | { ok: false; error: string };

/** Does this y/m/d exist on the calendar? */
function isRealDate(y: number, m: number, d: number): boolean {
  if (m < 1 || m > 12 || d < 1) return false;
  return d <= daysInMonth(y, m - 1);
}

function toIso(y: number, m: number, d: number): string {
  return `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

export type DateParts = { y: number; m: number; d: number; dayFirst: boolean };

/**
 * Read a typed date into year, month and day without asking whether the day exists, because a lunar
 * date such as 30 February is real. `null` means the text is not in a shape we accept.
 *
 * Accepted: `YYYY-MM-DD`, and `D/M/YYYY`, `M/D/YYYY`, `D-M-YYYY`, `D.M.YYYY` (and two-digit
 * day/month). ISO is unambiguous by definition. For the separated forms the day/month order is
 * read from the numbers themselves — a first part above 12 can only be a day, a second part above
 * 12 can only be a month — and **when both could be either, the day comes first**, which is the
 * order a South-Asian bio-data uses.
 */
export function readDateParts(input: string): DateParts | null {
  const raw = input.trim();
  const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(raw);
  if (iso) return { y: Number(iso[1]), m: Number(iso[2]), d: Number(iso[3]), dayFirst: false };

  const sep = /^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})$/.exec(raw);
  if (!sep) return null;
  const a = Number(sep[1]);
  const b = Number(sep[2]);
  const y = Number(sep[3]);
  return a <= 12 && b > 12 ? { y, m: a, d: b, dayFirst: false } : { y, m: b, d: a, dayFirst: true };
}

/**
 * Parse a typed solar date. The field echoes the parsed date, so a wrong guess about the day/month
 * order is visible and can be corrected rather than silently stored.
 */
export function parseTypedBirthDate(input: string): ParsedBirthDate {
  if (!input.trim()) return { ok: false, error: "Please enter your date of birth." };
  const parts = readDateParts(input);
  if (!parts) {
    return { ok: false, error: "Use YYYY-MM-DD, or DD/MM/YYYY (for example 19/03/1993)." };
  }
  if (!isRealDate(parts.y, parts.m, parts.d)) {
    return { ok: false, error: "That date doesn't exist. Check the day and month." };
  }
  return { ok: true, iso: toIso(parts.y, parts.m, parts.d), dayFirst: parts.dayFirst };
}

/** Parse a typed Korean lunar date and give the solar date it falls on. */
export function parseTypedLunarBirthDate(input: string, leap: boolean): ParsedBirthDate {
  if (!input.trim()) return { ok: false, error: "Please enter your date of birth." };
  const parts = readDateParts(input);
  if (!parts) {
    return { ok: false, error: "Use YYYY-MM-DD, or DD/MM/YYYY (for example 15/08/1962)." };
  }
  const solar = lunarToSolar(parts.y, parts.m, parts.d, leap);
  return solar.ok ? { ...solar, dayFirst: parts.dayFirst } : solar;
}

/** "19 March 1993" — the unambiguous echo of a parsed date. */
export function formatBirthDateForEcho(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return iso;
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])));
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(d);
}

/** "19/03/1993" — how a date is shown in the text field, in the order we read it. */
export function formatBirthDateForInput(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return iso;
  return `${m[3]}/${m[2]}/${m[1]}`;
}
