"""Korean lunar new year (설날) dates, so a report can say why its year animal may look wrong.

Saju changes year at 입춘, popular zodiac talk changes it at lunar new year, and most people simply use
the calendar year. For a birth early in the year the three can name different animals.

Dates come from the KASI-based `korean_lunar_calendar` tables and match ICU's `dangi` calendar.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

_FIRST_YEAR = 1900
# MMDD for each year from 1900 to 2049.
_DATES = (
    "0131", "0219", "0208", "0129", "0216", "0204", "0125", "0213", "0202", "0122",
    "0210", "0130", "0218", "0206", "0126", "0214", "0204", "0123", "0211", "0201",
    "0220", "0208", "0128", "0216", "0205", "0124", "0213", "0202", "0123", "0210",
    "0130", "0217", "0206", "0126", "0214", "0204", "0124", "0211", "0131", "0219",
    "0208", "0127", "0215", "0205", "0126", "0213", "0202", "0122", "0210", "0129",
    "0217", "0206", "0127", "0214", "0204", "0124", "0212", "0131", "0219", "0208",
    "0128", "0215", "0205", "0125", "0213", "0202", "0122", "0209", "0130", "0217",
    "0206", "0127", "0215", "0203", "0123", "0211", "0131", "0218", "0207", "0128",
    "0216", "0205", "0125", "0213", "0202", "0220", "0209", "0129", "0218", "0206",
    "0127", "0215", "0204", "0123", "0210", "0131", "0219", "0208", "0128", "0216",
    "0205", "0124", "0212", "0201", "0122", "0209", "0129", "0218", "0207", "0126",
    "0214", "0203", "0123", "0210", "0131", "0219", "0208", "0128", "0216", "0205",
    "0125", "0212", "0201", "0122", "0210", "0129", "0217", "0207", "0127", "0213",
    "0203", "0123", "0211", "0131", "0219", "0208", "0128", "0215", "0204", "0124",
    "0212", "0201", "0122", "0210", "0130", "0217", "0206", "0126", "0214", "0202",
)


def lunar_new_year(year: int) -> Optional[date]:
    """The solar date of lunar new year in `year`, or None outside 1900 to 2049."""
    index = year - _FIRST_YEAR
    if not 0 <= index < len(_DATES):
        return None
    return date(year, int(_DATES[index][:2]), int(_DATES[index][2:]))
