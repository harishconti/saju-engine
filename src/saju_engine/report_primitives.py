"""Shared report-layer primitives (B4, 2026-10-01 audit).

Every report generator (premium, compat, career, luck-cycle, cross-candidate)
used to carry its own copy of these tables/helpers, and the copies drifted
(S2/S3 were live client-visible consequences). Import from here; never
re-declare a copy in a report module.
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional, Tuple

from . import lookup as L
from .daeun import first_period_start_date

# Five broad 십신 classes keyed by the KOREAN ten-god code. Classify by this,
# never by substring of an English gloss (prose_fillers 2026-09-19 bug).
TENGOD_CLASS: Dict[str, str] = {
    "비견": "Companion", "겁재": "Companion",
    "식신": "Output", "상관": "Output",
    "편재": "Wealth", "정재": "Wealth",
    "편관": "Authority", "정관": "Authority",
    "편인": "Resource", "정인": "Resource",
}

# Short English ten-god names (lookup.TENGOD_EN without the Hanja suffix).
TENGOD_SHORT_EN: Dict[str, str] = {
    k: v.split(" (")[0] for k, v in L.TENGOD_EN.items()
}

CLASS_KO: Dict[str, str] = {
    "Companion": "비겁 (比劫)",
    "Output": "식상 (食傷)",
    "Wealth": "재성 (財星)",
    "Authority": "관성 (官星)",
    "Resource": "인성 (印星)",
}

CLASS_ORDER: List[str] = ["Companion", "Output", "Wealth", "Authority", "Resource"]

ELEMENT_COLORS: Dict[str, str] = {
    "Wood": "#27ae60", "Fire": "#e74c3c", "Earth": "#f39c12",
    "Metal": "#7f8c8d", "Water": "#3498db",
}

ELEMENT_EMOJI: Dict[str, str] = {
    "Wood": "🟢", "Fire": "🔴", "Earth": "🟡", "Metal": "⚪", "Water": "🔵",
}

_VERDICT_LABELS: Dict[str, str] = {
    "extreme": "Very Strong", "strong": "Strong", "balanced": "Balanced",
    # "extreme_weak" is tolerated but no longer emitted by strength (P2-W, d292746).
    "weak": "Weak", "extreme_weak": "Very Weak",
}


def verdict_label(verdict: str) -> str:
    """Client-facing label for a strength verdict. B4: replaces four copies,
    three of which printed "Extreme" for `extreme` (asymmetric with "Very Weak")."""
    return _VERDICT_LABELS.get(verdict or "balanced", "Balanced")


def _real(e: Optional[str]) -> Optional[str]:
    return e if e and e != "—" else None


def favorability(stem_e: Optional[str], branch_e: Optional[str],
                 favorable: Optional[str], supporting: Optional[str],
                 unfavorable: Optional[str]) -> str:
    """The single favorable/neutral/unfavorable rule (S3 + F-7): a 용신 or 희신
    hit is favorable, a 기신 hit unfavorable, both at once a wash (neutral).
    "—"/None sentinels never match."""
    hits = {stem_e, branch_e}
    good = {e for e in (_real(favorable), _real(supporting)) if e}
    bad = _real(unfavorable)
    fav_hit = bool(good & hits)
    unfav_hit = bad is not None and bad in hits
    if fav_hit and unfav_hit:
        return "neutral"
    if fav_hit:
        return "favorable"
    if unfav_hit:
        return "unfavorable"
    return "neutral"


def year_lean(stem_e: Optional[str], branch_e: Optional[str],
              favorable: Optional[str], supporting: Optional[str],
              unfavorable: Optional[str]) -> Tuple[str, str]:
    """(lean, element) for one year: `favorability` with the favorable side split in two.

    lean is "favorable" (용신), "supporting" (희신), "challenging" (기신), "mixed"
    (good and bad together) or "neutral" (neither). Every report that judges a year
    goes through `favorability`, so two sections cannot disagree about it.
    """
    hits = (stem_e, branch_e)
    status = favorability(stem_e, branch_e, favorable, supporting, unfavorable)
    good = next((e for e in (_real(favorable), _real(supporting)) if e and e in hits), "")
    if status == "favorable":
        return ("favorable" if good == favorable else "supporting"), good
    if status == "unfavorable":
        return "challenging", unfavorable or ""
    return ("mixed", good) if good else ("neutral", stem_e or "")


def wealth_visibility(chart) -> str:
    """Where the natal 재성 sits: "visible" on a stem, only "hidden" in a branch, or "absent"."""
    spots = [h.position for h in chart.ten_gods if TENGOD_CLASS.get(h.tengod) == "Wealth"]
    if any(spot.endswith("_stem") for spot in spots):
        return "visible"
    return "hidden" if spots else "absent"


NO_NATAL_WEALTH = ("No 재성 (Wealth) in the birth chart, on a stem or hidden in a branch — wealth routes "
                   "through the output, resource or authority channels, and through the 대운 and 세운 "
                   "that bring 재성 in.")


def plain(text: str) -> str:
    """Wrap a lay restatement as a single-line 'In plain words' blockquote."""
    return f"> **In plain words:** {text}"


PILLAR_LABELS = ("Year", "Month", "Day", "Hour")


def pillar_cells(chart, cell) -> List[str]:
    """`cell(pillar)` for year, month, day and hour; "Unknown" where the hour is missing."""
    return [cell(p) if p else "Unknown" for p in (chart.year, chart.month, chart.day, chart.hour)]


def unknown_time_note(chart, *, name: str = "", reader_confirmed: bool = False) -> List[str]:
    """What a reading without a birth time covers, leaves out, and is unsure of.

    Empty when the birth time is known. `name` labels the note in a two-person report.
    """
    if chart.time_known:
        return []
    s = chart.hour_sensitivity or {}
    label = f" ({name})" if name else ""
    text = (
        f"> **⚠ Birth-time note{label}:** the birth time is unknown, so this reading uses three "
        "pillars (year, month and day) and leaves the hour pillar out. It does not read what that "
        "pillar describes: later life, children and what you build toward."
    )
    if s and not reader_confirmed:
        tried = s["hours_tried"]
        text += (
            f" Checked against all {tried} possible birth hours, the favorable element stays the "
            f"same in {s['same_favorable']} and the strength reading in {s['same_strength']}, so "
            + ("read both as likely rather than certain."
               if min(s["same_favorable"], s["same_strength"]) >= 0.75 * tried
               else "hold them loosely until you can find the time.")
        )
    if chart.daeun:
        text += " Major-luck dates can move by up to about two months either way."
    if s.get("midnight_day"):
        text += (
            f" A birth close to midnight would also change the day pillar to "
            f"**{s['midnight_day']}**, and with it the whole reading."
        )
    lines = [text]
    if s.get("term_day"):
        (year_a, month_a), (year_b, month_b) = s["term_day"]
        pair = (f"month pillar is **{month_a}** for a birth earlier that day and **{month_b}** later"
                if year_a == year_b else
                f"year and month pillars are **{year_a}** and **{month_a}** for a birth earlier "
                f"that day, and **{year_b}** and **{month_b}** later")
        lines += ["", f"> **⚠ Season-change note{label}:** the Saju month changed on this birth "
                      f"date, so the {pair}. This reading uses **{chart.month.combined}**."]
    return lines


def bar(pct: float, width: int = 20) -> str:
    """ASCII presence bar: round(pct/100*width) filled cells of `width`."""
    filled = round(pct / 100 * width)
    return "█" * filled + "░" * (width - filled)


def first_period_start(chart) -> Optional[date]:
    """Precise calendar date the first 대운 decade begins (N-4)."""
    try:
        by, bm, bd = (int(x) for x in chart.birth_date.split("-"))
    except (ValueError, AttributeError):
        return None
    bh, bmi = 0, 0
    try:
        bh, bmi = (int(x) for x in (chart.birth_time or "00:00").split(":"))
    except (ValueError, AttributeError):
        pass
    direction = L.daeun_direction(chart.year.stem, chart.gender)
    return first_period_start_date(
        by, bm, bd, direction, hour=bh, minute=bmi,
        utc_offset=getattr(chart, "utc_offset", 9.0) or 9.0,
    )
