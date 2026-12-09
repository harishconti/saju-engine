import pytest

from saju_engine.engine import compute_chart

BASE = dict(gender="M", year=2000, month=1, day=1, hour=10)


@pytest.mark.parametrize(
    "override, message",
    [
        ({"utc_offset": 99}, "utc_offset"),
        ({"utc_offset": "9"}, "utc_offset"),
        ({"hour": 10.5}, "hour must be an integer"),
        ({"hour": True}, "hour must be an integer"),
        ({"minute": "30"}, "minute must be an integer"),
    ],
)
def test_bad_types_and_offsets_raise_value_error(override, message):
    with pytest.raises(ValueError, match=message):
        compute_chart(**{**BASE, **override})


def _geocoded(longitude):
    return {"solar_correction": {"longitude": longitude, "longitude_source": "geocoded"}}


def test_geocode_far_from_the_offset_meridian_is_refused():
    # A misspelt city can fuzzy-match a namesake abroad ("Atlantis" -> Florida, -80 degrees);
    # against UTC+9 that shifts solar time by ~14 hours and flips the day pillar.
    from saju_engine.engine import _reject_implausible_geocode

    with pytest.raises(ValueError, match="resolved to longitude"):
        _reject_implausible_geocode(_geocoded(-80.1), "Atlantis", None, 9.0)


@pytest.mark.parametrize(
    "raw, longitude",
    [
        (_geocoded(126.98), None),    # Seoul against UTC+9
        (_geocoded(-80.1), 126.98),   # explicit longitude wins over the geocode
        (_geocoded(-179.0), None),    # wraps around the antimeridian: UTC-12 .. +12 is near
    ],
)
def test_plausible_or_overridden_geocodes_are_accepted(raw, longitude):
    from saju_engine.engine import _reject_implausible_geocode

    offset = -12.0 if raw["solar_correction"]["longitude"] == -179.0 else 9.0
    _reject_implausible_geocode(raw, "Somewhere", longitude, offset)


def test_malformed_birth_time_does_not_fall_back_to_midnight():
    from saju_engine import engine

    chart = compute_chart(**BASE, reference_year=2026, reference_month=6, reference_day=1)
    chart.birth_time = "ten o'clock"
    with pytest.raises(ValueError, match="HH:MM"):
        engine._build_daeun(chart, utc_offset=9.0)
