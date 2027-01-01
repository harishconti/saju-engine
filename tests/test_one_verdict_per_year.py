"""Two sections, or two reports, must not judge the same year differently (R-08 to R-11)."""
import random
import re

import pytest

from saju_engine import report_primitives as RP
from saju_engine.engine import compute_chart
from saju_engine.premium_report import generate_premium_report

REF = dict(reference_year=2027, reference_month=6, reference_day=1)


def _chart(seed):
    r = random.Random(seed)
    return compute_chart(name="N", gender=r.choice("MF"), year=r.randint(1960, 2002),
                         month=r.randint(1, 12), day=r.randint(1, 28), hour=r.randint(0, 23),
                         utc_offset=9.0, longitude=127.0, **REF)


CHARTS = [_chart(i) for i in range(24)]


def _render(chart, tier):
    return generate_premium_report(chart, tier=tier, generation_date="2027-06-01")


@pytest.mark.parametrize("stem,branch,want", [
    ("Water", "Wood", ("favorable", "Water")),
    ("Wood", "Metal", ("supporting", "Metal")),
    ("Fire", "Wood", ("challenging", "Fire")),
    ("Water", "Fire", ("mixed", "Water")),
    ("Fire", "Metal", ("mixed", "Metal")),
    ("Wood", "Wood", ("neutral", "Wood")),
])
def test_year_lean(stem, branch, want):
    assert RP.year_lean(stem, branch, "Water", "Metal", "Fire") == want


@pytest.mark.parametrize("chart", CHARTS, ids=range(len(CHARTS)))
def test_deep_and_luck_cycle_give_each_year_the_same_lean(chart):
    marks = {int(y): m for y, m in re.findall(
        r"^\| (\d{4}) \| \S+ \| [^|]+ \| [^|]+ \| (\S+) \|$", _render(chart, "luck-cycle"), re.M)}
    deep = {int(y): lean for y, lean in re.findall(
        r"^\| (\d{4}) \| .*?— a (\w+)(?:-element)? year\.", _render(chart, "deep"), re.M)}
    want = {"favorable": "✅", "supporting": "✅", "challenging": "⚠️", "mixed": "—", "neutral": "—"}
    assert len(deep) >= 6
    assert {y: want[lean] for y, lean in deep.items()} == {y: marks[y] for y in deep}


@pytest.mark.parametrize("chart", CHARTS, ids=range(len(CHARTS)))
def test_commitment_years_match_between_table_and_windows(chart):
    md = _render(chart, "deep")
    window = next(line for line in md.splitlines() if line.startswith("Commitment timing is read from"))
    table = dict(re.findall(r"^\| (\d{4}) \| [^|]+ \| (\*\*\w+\*\* energy \+ .*) \|$", md, re.M))
    assert len(table) == 6
    assert "offset by )" not in md
    strongest = window.partition("signals converge: ")[2].partition("Years better suited")[0]
    private = window.partition("than to formalising: ")[2]
    for year, note in table.items():
        if f"**{year} " in strongest:
            assert "timing: **supported**" in note
        if re.search(rf"\b{year} \(", private):
            assert "better for deepening privately" in note


@pytest.mark.parametrize("chart", CHARTS, ids=range(len(CHARTS)))
def test_wealth_is_called_visible_only_when_it_is_on_a_stem(chart):
    others = [s for i, s in enumerate(chart.stems) if i != 2]
    wealth = {h.stem for h in chart.ten_gods if h.tengod in ("정재", "편재")}
    want = "visible" if wealth & set(others) else "hidden" if wealth else "absent"
    assert RP.wealth_visibility(chart) == want
    md = _render(chart, "deep")
    assert ("ten-gods show on a visible stem" in md) is (want == "visible")
    assert ("only as hidden stems inside a branch" in md) is (want == "hidden")


@pytest.mark.parametrize("chart", CHARTS, ids=range(len(CHARTS)))
def test_reports_make_no_claim_from_a_missing_or_wrong_element(chart):
    assert not re.search(r"\bNone\b(?! of the)", _render(chart, "career"))
    md = _render(chart, "luck-cycle")
    from saju_engine import lookup as L
    from saju_engine.yongsin import favorable_element
    fe = favorable_element(chart)
    output = L.GENERATES[chart.day_master_info["element"]]
    assert ("Output is your favorable element" in md) <= (output == fe.element)
    assert ("관성 is your unfavorable element" in md) <= (
        fe.unfavorable is not None and L.GENERATES[L.GENERATES[fe.unfavorable]] == chart.day_master_info["element"])
