"""Translation quality: phrase-level glosses, no bare-particle substitution."""
from pathlib import Path

import pytest

from saju_html import strip_engine_drafts, strip_source_citations, translate_inline

GOLDEN = sorted(Path(__file__).parent.joinpath("golden").glob("*.md"))

BAD = [
    "’s Mi",
    "storehouse 가",
    "people 석",
    "Kuigang (Commanding Star) (",
    "% Nurturing",
    "A to B",
    "B to A",
    "(Wealth mixed)",
    "(at a glance overview)",
]

GOOD = [
    "excess of B’s Unfavorable Element",
    "in A",
    "B’s Day Master element",
    "A’s Day Master element",
    "A (Sin) is B (Im)’s",
    "Couple Compatibility",
    "% Yang)",
    "Kuigang Star",
    "Mixed Wealth",
    "Compatibility at a Glance",
]


def _translate(path: Path) -> str:
    text = strip_engine_drafts(strip_source_citations(path.read_text(encoding="utf-8")))
    return translate_inline(text)


@pytest.fixture(scope="module")
def translated() -> dict:
    return {p.name: _translate(p) for p in GOLDEN}


@pytest.mark.parametrize("bad", BAD)
def test_no_garbled_phrases(translated, bad):
    hits = [n for n, t in translated.items() if bad in t]
    assert not hits, f"{bad!r} found in {hits}"


@pytest.mark.parametrize("good", GOOD)
def test_corrected_phrases_present(translated, good):
    assert any(good in t for t in translated.values()), good


def test_kuigang_source_line_renders_once(translated):
    for name, t in translated.items():
        for line in t.splitlines():
            if "Kuigang" in line and "charisma" in line:
                assert line.count("Kuigang") == 1, line


def test_cross_supply_meaning():
    out = translate_inline("A에 B의 기신 Metal 과다")
    assert out == "excess of B’s Unfavorable Element Metal in A"


def test_yin_yang_percent():
    assert "(38% Yang)" in translate_inline("결합 음양 불균형 (38% 양)")
    assert "(40% Yin)" in translate_inline("결합 음양 불균형 (40% 음)")


def test_tengod_tag():
    out = translate_inline("A (辛)는 B (壬)의 정인")
    assert out.startswith("A (Sin) is B (Im)’s")


def test_no_particle_injection():
    seen: set = set()
    out = translate_inline("의미 있는 분석", unmapped=seen)
    for injected in ("\u2019s", "people", "storehouse", " is ", " to "):
        assert injected not in out, out
    for kept in ("의", "있", "는", "분", "석"):
        assert kept in out, out
    assert {"의", "는", "분"} <= seen


def test_ordinary_sago_words_are_not_glossed_storehouse():
    # 사고 is only the 四庫 "storehouse" in the engine's "(사고)" contexts; an
    # ordinary word such as 사고방식 must stay ONE unmapped word, never
    # "storehouse 방식"-style fragments.
    seen: set = set()
    out = translate_inline("사고방식이 다르다", unmapped=seen)
    assert "storehouse" not in out
    assert "사고방식이" in out
    assert set("사고방식이") <= seen


def test_storehouse_sense_is_translated():
    assert translate_inline("a natal storehouse (사고) is clashed") == "a natal storehouse is clashed"
    assert "storehouse branch" in translate_inline("사고 지지 충")


def test_phrase_rules_are_anchored():
    # 두 분 must not eat the front of 두 분석; 한눈에 보기 / 재성 혼잡 likewise.
    assert "the couple" not in translate_inline("두 분석")
    assert translate_inline("두 분은 잘 맞습니다").startswith("the couple")
    assert "At a Glance" not in translate_inline("한눈에 보기좋은")
    assert "Mixed Wealth" not in translate_inline("재성 혼잡함")


def test_unmapped_run_stays_one_word():
    out = translate_inline("결핍과 갈등")
    assert "결 핍" not in out and "갈 등" not in out
    out2 = translate_inline("갈등")
    assert out2 == "갈등"


def test_generic_words_do_not_fire_inside_other_words():
    for word in ("일부러", "불일치", "교차점", "원소리"):
        out = translate_inline(word)
        assert out == word, (word, out)
    assert "partial" in translate_inline("A → B 용신 Fire 일부 공급")
    assert "cross" in translate_inline("십신 교차")


def test_unknown_hangul_word_with_mapped_syllables_stays_whole():
    # 귀인배우 contains the branch/stem syllable 인; it must not become "귀 In (Tiger) 배 우".
    assert translate_inline("학파") == "학파"


def test_bigyeon_glossed_as_companion():
    for src in ("비견", "比肩", "비견 (比肩)"):
        out = translate_inline(src)
        assert "Pillar" not in out, (src, out)
        assert out.replace("(", "").replace(")", "").split() == ["Companion"], (src, out)


def test_ipha_solar_term_is_lixia():
    out = translate_inline("입하 (立夏)")
    assert "Lihai" not in out
    assert "Lixia" in out and "Start of Summer" in out
    assert "Lihai" not in translate_inline("입하")


# ── P5-hangul-tokens (2026-10-07) ───────────────────────────────────────────

def test_trailing_particle_after_phrase_term_is_consumed():
    # Phrase rules consume the optional particle, so no stray 을/은/는 reaches
    # the CJK tokenizer (where 은 -> Yin and 을 -> 乙 mis-fires).
    assert translate_inline("재성 혼잡은 뚜렷하다").startswith("Wealth mixed")
    assert "Yin" not in translate_inline("재성 혼잡은 뚜렷하다")
    assert translate_inline("일부는 그렇다").startswith("partial")
    assert translate_inline("월령을 기준으로") == "month command 기준으로"
    assert translate_inline("심함을 보인다") == "severe 보인다"


def test_particle_is_not_mistaken_for_a_stem_or_branch():
    # 을 (乙) / 은 (Yin) must not be read out of a grammatical particle.
    for src in ("월령을", "심함을", "투출을", "천을귀인을"):
        out = translate_inline(src)
        assert "Eul" not in out, (src, out)
        assert "Yin" not in out, (src, out)


def test_british_american_spelling_parenthetical_is_not_doubled():
    # plain_glossary.py uses the British "Unfavourable" while the Hanja map uses
    # the American "Unfavorable"; a Hanja parenthetical after its own English
    # must not be expanded into a repeat.
    assert translate_inline("Unfavourable Element (忌神)", gloss=True) == (
        "Unfavourable Element (忌神)")
    assert translate_inline("Unfavourable Element (忌神)") == "Unfavourable Element"
    # The fold is limited to -our stems: "four" is not "for".
    assert translate_inline("four (for)") == "four (for)"


def test_repeated_parenthetical_collapses_mid_sentence():
    # The collapse regex matches from the leftmost word, so the gloss must be
    # compared against the head's last words, not the whole head.
    assert translate_inline("We note the Direct Officer (Direct Officer) here") == (
        "We note the Direct Officer here")


def test_tengod_hanja_parenthetical_is_not_doubled():
    # 정관 -> "Direct Officer (Authority)" but 正官 -> "Direct Officer"; the
    # placeholder dedup cannot see the mismatch, so the pre-rule drops the
    # Hanja gloss (P5-hangul-tokens).
    out = translate_inline("정관 (正官)")
    assert out == "Direct Officer (Authority)", out
    assert "Direct Officer (Authority) (Direct Officer)" not in out
    # 편재/정인 map straight to English (no authoritative parenthetical), so the
    # Hanja gloss must simply be dropped.
    assert translate_inline("편재 (偏財)") == "Indirect Wealth"
    assert translate_inline("정인 (正印)") == "Direct Resource"
    assert translate_inline("상관 (傷官)") == "Hurting Officer (Output)"


@pytest.mark.parametrize("text, expected", [
    ("With **辛** (Sin (Yin Metal, 辛金)) as your Day Master",
     "With **Sin (辛)** (Yin Metal, 辛金) as your Day Master"),
    ("#### Month Pillar — 辛亥 (Sin (Yin Metal, 辛金))",
     "#### Month Pillar — Sin Hae (辛亥) (Yin Metal, 辛金)"),
    ("Pattern (Companion (比肩)) here", "Pattern (Companion (比肩)) here"),
    ("(one (two (three)) four)", "(one (two (three)) four)"),
])
def test_nested_parentheses_restore_fully(text, expected):
    """Parentheses inside parentheses used to leave an internal marker behind,
    which clients saw as "Sin \ufffd32\ufffd" in every paid report (2027-01-01)."""
    assert translate_inline(text, gloss=True) == expected


def test_no_internal_marker_reaches_any_rendered_golden():
    from pathlib import Path
    for path in sorted((Path(__file__).parent / "golden_html").glob("*.html")):
        text = path.read_text(encoding="utf-8")
        assert "\x00" not in text and "\ufffd" not in text, path.name
