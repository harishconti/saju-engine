"""Early-year births and hour-edge births say what a client would otherwise take for an error."""
from datetime import date

import pytest

from saju_engine import report_primitives as RP
from saju_engine.compat_report import generate_compat_report
from saju_engine.engine import compute_chart
from saju_engine.lunar_new_year import lunar_new_year
from saju_engine.premium_report import generate_premium_report

REF = dict(reference_year=2026, reference_month=6, reference_day=1)


def chart(y, m, d, h=12, mi=0, **extra):
    return compute_chart(name="Ann", gender="F", year=y, month=m, day=d, hour=h, minute=mi,
                         utc_offset=9.0, longitude=126.98, **REF, **extra)


@pytest.mark.parametrize("year,want", [
    (1900, date(1900, 1, 31)), (1985, date(1985, 2, 20)), (1990, date(1990, 1, 27)),
    (2000, date(2000, 2, 5)), (2024, date(2024, 2, 10)), (2027, date(2027, 2, 7)), (1899, None), (2050, None),
])
def test_lunar_new_year(year, want):
    assert lunar_new_year(year) == want


@pytest.mark.parametrize("born,saju,also", [
    # Between lunar new year and 입춘: a Snake by Saju, a Horse by the lunar calendar.
    ((1990, 2, 1), "1989 己巳 (Snake)", "know yourself as a Horse"),
    # Before both: only a calendar-year list disagrees.
    ((1990, 1, 10), "1989 己巳 (Snake)", "calendar year alone would say Horse"),
    # Between 입춘 and lunar new year: an Ox by Saju, a Rat by the lunar calendar.
    ((1985, 2, 10), "1985 乙丑 (Ox)", "know yourself as a Rat"),
])
def test_early_year_births_explain_the_year_animal(born, saju, also):
    note = RP.year_animal_note(chart(*born))[0]
    assert saju in note and also in note
    assert note in generate_premium_report(chart(*born), tier="essential", generation_date="2026-06-01")


def test_other_births_get_no_year_animal_note():
    for born in ((1990, 2, 20), (1990, 6, 15), (1990, 12, 31)):
        assert RP.year_animal_note(chart(*born)) == []


def test_year_animal_note_works_without_a_birth_time_and_for_couples():
    unknown = compute_chart(name="Ann", gender="F", year=1990, month=2, day=1, time_known=False,
                            utc_offset=9.0, longitude=126.98, **REF)
    md = generate_compat_report(unknown, chart(1990, 6, 15), "Ann", "Ben", tier="basic")
    assert md.count("Year-animal note (Ann)") == 1 and "Year-animal note (Ben)" not in md


def test_hour_edge_matches_the_chart_a_few_minutes_away():
    """The claim about the other side must be what the engine says for that side."""
    checked = changed = 0
    for day in range(1, 29):
        for minute in range(0, 60, 7):
            c = chart(1988, 8, day, 15, minute)
            if not c.hour_edge:
                continue
            checked += 1
            dist = c.solar_correction["hour_boundary"]["distance_minutes"] + 1
            sides = [chart(1988, 8, day, *divmod(15 * 60 + minute + s * dist, 60)) for s in (1, -1)]
            other = next(s for s in sides if s.hour.combined != c.hour.combined)
            assert c.hour_edge["hour"] == other.hour.combined
            assert c.hour_edge["strength"] == other.strength_assessment["verdict"]
            text = RP.hour_edge_consequence(c)
            same = (other.strength_assessment["verdict"] == c.strength_assessment["verdict"]
                    and c.hour_edge["favorable"] == c.hour_edge["primary_favorable"])
            assert ("holds either way" in text) is same
            changed += not same
            assert text in generate_premium_report(c, tier="sample", generation_date="2026-06-01")
    assert checked > 20 and changed


def test_hour_edge_is_absent_in_the_middle_of_an_hour():
    c = chart(1990, 6, 15, 14, 30)
    assert c.hour_edge is None and RP.hour_edge_consequence(c) == ""


def test_midnight_edge_names_the_other_day_pillar_when_it_changes():
    found = [c for mi in range(0, 60, 3) for h in (22, 23)
             if (c := chart(1990, 6, 15, h, mi, convention="chinese")).hour_edge
             and c.hour_edge["day"] != c.day.combined]
    assert found
    for c in found:
        assert "changes the Day Master" in RP.hour_edge_consequence(c)
