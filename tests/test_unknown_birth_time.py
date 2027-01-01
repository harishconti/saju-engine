"""An unknown birth time is read from three pillars, never from an assumed noon (R-07)."""
import re

import pytest

from saju_engine.compat_report import generate_compat_report
from saju_engine.engine import compute_chart
from saju_engine.premium_report import generate_premium_report

REF = dict(reference_year=2026, reference_month=6, reference_day=1)
ANN = dict(name="Ann", gender="F", year=1990, month=6, day=15, utc_offset=9.0, longitude=126.98)
BEN = dict(name="Ben", gender="M", year=1985, month=12, day=20, utc_offset=9.0, longitude=126.98)
# 입춘 1994 fell in the morning of 4 February in Seoul.
TERM_DAY = dict(name="Cho", gender="F", year=1994, month=2, day=4, utc_offset=9.0, longitude=126.98)
TIERS = ["sample", "essential", "deep", "career", "luck-cycle", "companion", "fullmap"]


def unknown(person, **extra):
    return compute_chart(**person, **extra, time_known=False, **REF)


def assert_no_invented_time(md):
    assert "12:00" not in md
    assert not re.search(r"\bnoon\b", md, re.I)
    assert "Time method" not in md


def test_the_chart_has_three_pillars_and_no_time():
    chart = unknown(ANN)
    assert chart.hour is None
    assert [p.combined for p in chart.pillars] == ["庚午", "壬午", "辛亥"]
    assert len(chart.stems) == 3
    data = chart.to_dict()
    assert data["birth_time"] is None and data["time_known"] is False


def test_an_hour_passed_with_an_unknown_time_is_ignored():
    assert unknown(ANN, hour=3, minute=10).to_dict() == unknown(ANN).to_dict()


def test_a_known_time_is_still_required_when_time_known_is_left_alone():
    with pytest.raises(ValueError):
        compute_chart(**ANN, **REF)


def test_sensitivity_counts_come_from_the_twelve_real_hours():
    chart = unknown(ANN)
    real = [compute_chart(**ANN, hour=h, **REF) for h in range(1, 24, 2)]
    verdict = chart.strength_assessment["verdict"]
    s = chart.hour_sensitivity
    assert s["hours_tried"] == 12
    assert s["same_strength"] == sum(c.strength_assessment["verdict"] == verdict for c in real)


@pytest.mark.parametrize("tier", TIERS)
@pytest.mark.parametrize("person", [ANN, BEN, TERM_DAY], ids=lambda p: p["name"])
def test_every_tier_renders_without_an_hour(person, tier):
    md = generate_premium_report(unknown(person), tier=tier, generation_date="2026-06-01")
    assert_no_invented_time(md)
    if tier not in ("career", "luck-cycle"):
        assert md.count("Birth-time note") == 1
    assert "birth time unknown" in md


@pytest.mark.parametrize("tier", ["basic", "deep"])
@pytest.mark.parametrize("a_known", [True, False])
def test_couples_reports_name_the_partner_without_a_time(tier, a_known):
    a = compute_chart(**ANN, hour=10, **REF) if a_known else unknown(ANN)
    md = generate_compat_report(a, unknown(BEN), "Ann", "Ben", tier=tier)
    assert_no_invented_time(md)
    assert "Birth-time note (Ben)" in md
    assert ("Birth-time note (Ann)" in md) is (not a_known)
    assert md.count("The compatibility score is read from the pillars we have") == 1


def test_a_season_change_on_the_birth_date_names_both_months():
    md = generate_premium_report(unknown(TERM_DAY), tier="essential", generation_date="2026-06-01")
    note = next(line for line in md.splitlines() if "Season-change note" in line)
    for pillar in ("癸酉", "乙丑", "甲戌", "丙寅"):
        assert pillar in note


def test_a_known_time_gets_no_unknown_time_note():
    md = generate_premium_report(compute_chart(**ANN, hour=10, **REF), tier="essential",
                                 generation_date="2026-06-01")
    assert "Birth-time note" not in md and "Unknown" not in md
