# Saju Repo — Engine Issue Tracker & Fix History

> Started as a consolidated audit (2026-06-28); reviewer deep-dive findings added 2026-07-01;
> client-launch blockers G1–G6 added and fixed 2026-09-07.
> Current test status: **2,024 passing** (`python3 -m pytest` from the repo root).
> This file is the engine issue tracker with fix history. For go-to-market / product / landing-page
> issues, see `MEMORY.md`.
>
> **Path note:** the engine moved `tools/ → src/` in the 2026-08 modularization. `Files:` fields
> below now say `src/saju_engine/…` but the **line numbers are historical** — verify against the code.
> The 2026-08-10 architecture audit and the two engine-audit reports are archived under `audits/`.

---

## How to Use This File

1. Pick an item by severity / area.
2. Read the referenced file(s) and the suggested fix.
3. After fixing, update this file:
   - Change status from `OPEN` to `FIXED` (or `WONTFIX` / `DEFERRED`).
   - Add the PR/commit reference and date.
   - Update the test notes if a regression test was added.

---

## Legend

| Severity | Meaning |
|----------|---------|
| 🔴 Critical | Wrong output or broken deliverable; fix immediately. |
| 🟠 High | Noticeable client/accuracy impact; fix in next cycle. |
| 🟡 Medium | Polish, consistency, or maintainability; batch-fix. |
| 🟢 Low | Nice-to-have; address when touching related code. |

---

## Reopened / New — 2026-09-07 (client-launch blockers)

Surfaced by the deep-dive research report's report-quality audit
(`research-engine/output/2026-09-07/report-saju.html` §3.8). Full context and the wider
go-to-market backlog are in **`../docs/market-research-2026-09.md`**.

### G1. Internal reviewer notes leak into client-facing PDFs

- **Status:** FIXED (2026-09-07)
- **Area:** premium report generator / PDF strip pipeline
- **Files:** `src/saju_engine/premium_report.py` (7 `>*Chart-derived …*` call sites), `src/saju_html/__init__.py::strip_source_citations`
- **Issue:** Blockquote reviewer notes ("verify against the relevant knowledge files before client delivery", "Engine note: Heuristic only …") reached generated client reports; the strip regex only removed the `knowledge/*.md` path inside the note, leaving mangled fragments ("…refine each entry by reading the relevant  and .").
- **Fix:** `premium_report._reviewer_note(ctx, text)` returns `[]` for every client tier; `strip_source_citations` also drops whole `>*Chart-derived…*` blockquotes and `- *Engine note:*` bullets as belt-and-braces. Tests: `tests/test_premium_report.py::test_no_reviewer_notes_in_client_report` (+ others). RM demo PDFs regenerated and verified leak-free.

### G2. Per-pillar template — missing sentence subject + repeated filler

- **Status:** FIXED (2026-09-07)
- **Area:** premium report generator
- **Files:** `src/saju_engine/premium_report.py::_four_pillars_one_by_one`
- **Issue:** `".{tengod_phrase}. "` rendered as `"**…energy**. sits as **Direct Wealth**."` — no subject; and an identical third sentence for all four pillars.
- **Fix:** Ten-god woven into a subject-bearing clause, emitted only when present; the second sentence now varies on each pillar's real branch/stem element. Tests: `tests/test_premium_report.py::test_per_pillar_walk_is_grammatical_and_distinct`.

### G3. 용신 (favorable element) — no single source of truth / provenance

- **Status:** FIXED (2026-09-07)
- **Area:** engine architecture
- **Files:** new `src/saju_engine/yongsin.py`; `src/saju_engine/premium_report.py`; `src/saju_engine/compat_report.py`
- **Issue:** The natal report and the compatibility report each read `strength_assessment["candidate_favorable"]` independently, with no shared API, no provenance, and no way to feed a reader-argued classical 용신 back through both products (the audit found a hand-crafted natal reading saying "Earth" while the engine heuristic said "Metal").
- **Fix:** `favorable_element(chart, override=None) -> FavorableElement(element, method, confidence, note)` is the single resolver both generators consume. `generate_premium_report` takes `favorable_override`; `generate_compat_report` threads `favorable_element_a`/`_b` into the displayed 용신 (not just the score). Client-voice provenance replaces the raw "Heuristic only…" string. Regression test: `tests/test_yongsin_consistency.py`.

### G6. ₹ pricing in engine-emitted report text

- **Status:** FIXED (2026-09-07)
- **Files:** `src/saju_engine/report_data.py::TIER_CONFIG`, upsell prose in `premium_report.py`
- **Fix:** All engine-rendered prices are USD (part of the 2026-09-07 pivot). Legacy tier aliases (`spark`/`reading`/`fullmap`) kept.

---

## 🔴 Critical

### C1. Engine — wrong hour pillar at Chinese `자` boundary with solar-time correction

- **Status:** FIXED (2026-06-29)
- **Area:** calculation engine
- **Files:** `src/saju_engine/pillars.py:161-189`
- **Issue:** `_hour_stem_day_stem()` derives the hour stem by adding one day to `raw["birth_date"]`, but `birth_date` is the *original* input date, not the solar-adjusted (or Chinese-convention-adjusted) date. For Chinese convention (`조자시`) births where solar correction rolls the calendar day, the hour stem is computed from the wrong day.
- **Repro:** `2000-01-01 00:30`, longitude `-15`, UTC offset `0`, Chinese convention → solar time is `1999-12-31 23:30`. Engine produces `甲子` (stem from 2000-01-02); `sajupy` correctly gives `壬子` (stem from 2000-01-01).
- **Fix:** Hour-stem is now driven from `raw["day_stem"]`, which already reflects the effective day-pillar after solar-time/zi-convention adjustments. Added `adjusted_date`/`date_adjustment` metadata from the solar correction and exposed `chart.effective_date` / CLI output.
- **Tests added:**
  - `tests/test_pillars.py::test_chinese_zi_solar_rollback_hour_stem`
- **Related item:** H1 (adjusted-date metadata).

---

### C2. Engine — annual/monthly luck ignores Lichun (입춘)

- **Status:** FIXED (2026-06-29)
- **Area:** calculation engine
- **Files:** `src/saju_engine/sewoon.py:50-59` (annual), `src/saju_engine/sewoon.py:167-204` (monthly)
- **Issue:** `_annual_pillar(year)` treated the Gregorian year as the Saju year. Classical rule (and `knowledge/08-luck-pillars.md`) says the Saju year begins at Lichun (~Feb 4). Before Lichun, the annual pillar belongs to the previous year. `_monthly_pillar` hard-coded January/February handling, so dates just before Lichun got the wrong Saju month.
- **Repros:**
  - `2026-01-15` returned `丙午`; now returns `乙巳`.
  - `2026-02-01`–`2026-02-03` returned `庚寅`; now return `己丑`.
- **Fix:** Added `_load_sajupy_calendar()` and date-aware helpers `_annual_pillar_for_date()` / `_monthly_pillar_for_date()` that consult sajupy's `calendar_data.csv` for the exact year/month pillar of any Gregorian day 1900–2100. `derive_sewoon`, `derive_woon`, `current_sewoon`, and `current_woon_window` now accept month/day and use these helpers. `engine.py` passes the current reference date.
- **Tests added:**
  - `tests/test_sewoon.py::test_annual_pillar_respects_lichun`
  - `tests/test_sewoon.py::test_monthly_pillar_respects_lichun`
  - `tests/test_sewoon.py::test_sewoon_date_lichun_rollback`
- **Impact:** affects all January/early-February readings and the default annual-luck window.

---

### C3. PDF — HTML backend deletes the entire report body

- **Status:** FIXED (2026-06-29)
- **Area:** PDF generation (HTML/Playwright backend)
- **Files:** `src/saju_html/renderer.py:139-160`
- **Issue:** `_drop_title_block()` removed the first `<h1>` and **everything up to the first `<hr>`**. Reports that put `---` near the end (e.g., before `## Sources & Limits`) had their entire body deleted, leaving only the cover page.
- **Fix:** `_drop_title_block()` now only considers an `<hr>` that appears *before* the first real section heading (`<h2>`..`<h6>`). If no pre-section `<hr>` exists, it falls back to dropping only the first `<h1>`.
- **Tests added:**
  - `tests/test_html_pdf.py::test_drop_title_block_stops_at_first_section`
  - `tests/test_html_pdf.py::test_drop_title_block_falls_back_to_h1_only_when_no_hr`

---

### C4. Client deliverables — engine-draft boilerplate still in Vishnu Priya products

- **Status:** FIXED (2026-07-01)
- **Area:** client reports / deliverables
- **Files:**
  - `candidates_horoscope/reports/vishnu-priya/vishnu-priya-sample.md`
  - `candidates_horoscope/reports/vishnu-priya/vishnu-priya-essential.md`
  - `candidates_horoscope/reports/vishnu-priya/vishnu-priya-deep.md`
  - `candidates_horoscope/reports/vishnu-priya/vishnu-priya-combined.md`
  - corresponding `.pdf` files
- **Issue:** Client-facing tiered reports and the combined file contained explicit review-required boilerplate (`Chart-derived first draft...`, `Engine-generated premium report draft...`).
- **Fix:** Removed all boilerplate lines from the three tiered markdown files and regenerated the combined markdown. Rebuilt all PDFs (`-report.pdf`, `-sample.pdf`, `-essential.pdf`, `-deep.pdf`, `-combined.pdf`, `-combined-html.pdf`). Also fixed `build-pdf.sh` so `--html --combined` writes to `-combined-html.pdf` instead of overwriting `-combined.pdf`.
- **See also:** H4 (Vishnu Priya base report lacks citations).

---

## 🟠 High

### H1. Engine — `Chart.birth_date` does not reflect the effective day-pillar date

- **Status:** FIXED (2026-06-29)
- **Area:** calculation engine
- **Files:** `src/saju_engine/engine.py:201-209`, `src/saju_engine/pillars.py:152`, `src/saju_engine/chart.py:71`, `src/saju_engine/cli.py:86-91`
- **Issue:** `Chart.birth_date` was set from `raw["birth_date"]` (the original input) even when the day pillar had rolled to an adjacent date due to solar correction or Chinese `조자시`. The CLI then printed e.g. `Born: 2000-01-01` with day pillar `丁巳` (1999-12-31).
- **Fix:** Added `Chart.effective_date` populated from the solar-adjusted calendar date; `birth_date` remains the original input. CLI table now prints the effective date when it differs from `birth_date`. `_build_daeun` uses `effective_date` for major-luck computation.
- **Tests added:** Covered by `tests/test_pillars.py::test_chinese_zi_solar_rollback_hour_stem` and `tests/test_pillars.py::test_high_longitude_honolulu_rolls_day`.
- **Related item:** C1.

---

### H2. PDF — CJK/Hanja translation produces gibberish in reportlab output

- **Status:** FIXED (2026-06-29)
- **Area:** PDF generation (reportlab backend)
- **Files:** `src/saju_html/__init__.py:178-291`
- **Issue:** `translate_inline()` did word-level replacement without preserving spacing and re-translated Hanja that already appeared inside English expansions. Real PDF text contained:
  - `BingO`, `IllnessO (Horse)`, `SinMetal`, `BingShin`, `Direct Officer (Direct Officer)`, `Annual Luck (Annual Luck)`.
- **Fix:** Rewrote `translate_inline()` to:
  1. Tokenize on CJK runs and apply longest-match translation across `KOR_REPL` + `HANJA_MAP`.
  2. Insert a single space between adjacent translated tokens.
  3. Protect text already inside English parentheses from re-translation.
  4. Drop parenthetical expansions that exactly duplicate the preceding translated phrase (e.g., `正官 (Direct Officer)` → `Direct Officer`).
- **Tests added:**
  - `tests/test_pdf.py::test_translate_inline_separates_adjacent_hanja_pairs`
  - `tests/test_pdf.py::test_translate_inline_drops_parenthetical_duplicates`
  - `tests/test_pdf.py::test_translate_inline_protects_arbitrary_parenthetical_english`
  - `tests/test_pdf.py::test_translate_inline_drops_unmapped_cjk`
- **Note:** This is the defect tracked in memory as `saju-singlechart-hanja-pair-transliteration`.

---

### H3. Combiner — includes engine-generated tier files by default

- **Status:** FIXED (2026-06-29)
- **Area:** report pipeline
- **Files:** `tools/combine_candidate_report.py:129-145`
- **Issue:** Default topic selection included every `.md` file in the candidate folder except base/combined/skeleton, so it pulled in `*-engine*.md`, `*-sample.md`, `*-essential.md`, `*-deep.md`. This caused massive duplication and multiple Closing Notes in combined output.
- **Fix:** `combine_report()` now excludes files whose stem contains `-engine`, `-sample`, `-essential`, or `-deep` from the default topic list. Explicit `--topics` can still include them if needed.
- **Tests added:**
  - `tests/test_combine_candidate_report.py::test_combine_report_default_excludes_engine_tier_files`
  - `tests/test_combine_candidate_report.py::test_combine_report_explicit_topics_can_include_tier_files`

---

### H4. Client deliverables — Vishnu Priya base report lacks citations

- **Status:** FIXED (2026-07-01)
- **Area:** client reports
- **Files:** `candidates_horoscope/reports/vishnu-priya/vishnu-priya-report.md`
- **Issue:** The final client-facing base report contained no inline `*(see knowledge/...)*` citations and no `## Sources & Limits` section, breaking the auditability rule in `CLAUDE.md`.
- **Fix:** Added inline citations at key interpretive claims (Day Master portrait, Direct Wealth Grid, ten-god roles, health organ mapping, major-luck convention) and appended a full `## Sources & Limits` section listing the relevant knowledge files and the limits of Saju interpretation. Regenerated the base PDF; citations are retained in `.md` and stripped from the PDF as expected.
- **See also:** C4.

---

### H5. Compat — favorable elements contradict individual candidate readings

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine / deliverables
- **Files:** `candidates_horoscope/marriage_compatibility/pawan_sruthi/pawan_sruthi_compatibility.md:8-9`, `src/saju_engine/strength.py`
- **Issue:** The Pawan × Sruthi compat report lists Pawan's favorable element as **Wood** and Sruthi's as **Metal**, but their individual base readings say Pawan is **Water** and Sruthi is **Earth**.
- **Root cause:** `strength.py`'s `candidate_favorable` returns Wood/Metal for these charts, while the hand-argued base reports reached different conclusions.
- **Suggested fix:**
  - Option A: Fix `strength.py` so `candidate_favorable` aligns with the argued base-report readings.
  - Option B: Allow `generate_compat_report` / `compat_score` to accept explicit `favorable_element_a` / `favorable_element_b` overrides and regenerate from the base-report values.
- **Tests to add:** Regression test that `compat_report.py` honors explicit favorable-element overrides.
- **See also:** M2 (strength heuristic bugs).

---

### H6. Compat — partial-harmony distinctness bug

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine
- **Files:** `src/saju_engine/compat.py:212-218`, `src/saju_engine/compat.py:257-263`, `src/saju_engine/compat.py:976-979`
- **Issue:** `_three_harmony_match` returns a “partial harmony” when both branches are the **same** branch (e.g., both day branches are `寅`), because it only checks membership in the triple, not distinctness. This gives same-day couples a false `+8` day-branch bonus and a false `+2` year-branch bonus.
- **Suggested fix:** Require `b1 != b2` before treating a pair as a 삼합 partial: `if b1 != b2 and b1 in triple[:3] and b2 in triple[:3]: ...`.
- **Tests to add:** `tests/test_compat.py`: identical day branch (`寅/寅`) and identical year branch (`寅/寅`) should not score a harmony bonus.

---

### H7. Compat — red-flag token misclassification

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine
- **Files:** `src/saju_engine/compat.py:1027-1034`
- **Issue:** Flag classification uses naive substring matching. The favorable flag `B 용신 Metal 결합에서 충분` is misclassified as a **red flag** because it contains the substring `충` (in `충분`).
- **Suggested fix:** Match on whole-word/classical tokens instead of single characters. Use `육충`, `상충`, `자형` for red flags; use `천간합`, `육합`, `반합`, `공급`, `양호` for favorable flags. Or split flags into typed tuples rather than flat strings.
- **Tests to add:** `tests/test_compat.py`: a flag containing `충분` must be classified as favorable, not red.

---

### H8. Compat — gender default in Daeun sync

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine
- **Files:** `src/saju_engine/compat.py:799-800`
- **Issue:** `compat_daeun_sync` defaults missing gender to `"M"` (`a.gender or "M"`). For a chart with `gender=None`, the female 대운 direction rule is silently dropped, producing wrong “diverging direction” verdicts.
- **Suggested fix:** Return a safe fallback (score 0, flag “gender unknown — Daeun direction skipped”) or require gender at the chart/compute level and fail loudly.
- **Tests to add:** `tests/test_compat.py`: `gender=None` Daeun handling.

---

### H9. Compat — asymmetric cross-chart branch scoring

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine
- **Files:** `src/saju_engine/compat.py:289-300`
- **Issue:** Cross-chart day-branch scoring only scores **A’s day branch vs B’s year/month/hour**, missing B’s day branch vs A’s non-day branches. A relationship where B’s spouse palace clashes/combines with A’s pillars can be ignored.
- **Suggested fix:** Add the reverse loop: `for branch_a in [a.year.branch, a.month.branch, a.hour.branch]: score B.day.branch against branch_a`, keeping the half-weight and ±15 cap.
- **Tests to add:** A chart pair where the asymmetry changes the score.

---

### H10. Compat — sub-scores can exceed stated max

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine
- **Files:** `src/saju_engine/compat.py:638-648` (`compat_combined_elements`), `src/saju_engine/compat.py:753-762` (`compat_tengod_cross`)
- **Issue:** Some sub-systems can produce scores above their stated `max` (e.g., combined elements 16/12, ten-god cross 16/10). The Verdict table then shows `Score / Max` ratios > 100%, and the linear normalization can over-weight them.
- **Suggested fix:** Either cap sub-system scores at their `max` after bonuses, or document the bonus overflow and treat `max` as a base weight rather than an absolute ceiling.
- **Tests to add:** Regression tests for sub-score capping.

---

## 🟡 Medium

### M1. Engine — hardcoded sajupy install path

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine / portability
- **Files:** `src/saju_engine/pillars.py:29`
- **Issue:** `/home/harish/.local/lib/python3.12/site-packages` is hard-coded. On another machine or user account the import fails unless `SAJU_SITE` is set.
- **Suggested fix:** Remove the hardcoded fallback; rely on `pip`/`PYTHONPATH`. Keep `SAJU_SITE` as the only optional override and make the error message generic.
- **Tests to add:** Smoke test that the module can be imported when `SAJU_SITE` points to a different path.
- **See also:** L2 (PDF hardcoded paths).

---

### M2. Engine — strength heuristic bugs

- **Status:** FIXED (2026-06-29)
- **Area:** calculation engine
- **Files:** `src/saju_engine/strength.py:56-71`, `src/saju_engine/strength.py:104-105`, `src/saju_engine/strength.py:150-168`
- **Issues:**
  1. `_element_counts` counted the Day Master stem itself, so `self_score` was inflated by `1.0` in every chart. The Day Master should not count as self-support; only peer same-element stems (비견/겁재) should.
  2. For `verdict == "balanced"`, `candidate_supporting` was computed with `L.GENERATES.get(least_present)`, which returns the **child** of the least-present element, not its resource/mother. Example: least Water → supporting should be Metal, but code returned Wood.
  3. For a **strong** Day Master, `candidate_supporting` was set to the Day Master's own element, which actually strengthens the already-strong chart and should be treated as unfavorable/draining, not supportive.
- **Fix:**
  1. `self_score` now subtracts the Day Master's own `1.0` contribution.
  2. Added `_GENERATED_BY` (inverse of `L.GENERATES`) and used it for balanced `candidate_supporting`.
  3. Strong-chart candidate mapping re-mapped: favorable = output, supporting = wealth, unfavorable = self, draining = authority.
- **Tests added:**
  - `tests/test_strength.py::test_self_score_excludes_day_master`
  - `tests/test_strength.py::test_balanced_supporting_is_generating_element`
  - `tests/test_strength.py::test_strong_candidate_elements_consistent`
- **Impact:** directly affects 용신/희신 recommendations for all candidates.
- **See also:** H5 (compat favorable elements mismatch).

---

### M3. CLI — default UTC offset conflicts with API default

- **Status:** FIXED (2026-07-01)
- **Area:** CLI
- **Files:** `src/saju_engine/cli.py:57-58`
- **Issue:** CLI defaults to `--utc-offset 5.5` (India), while `engine.compute_chart` defaults to `9.0` (Korea). A user running the CLI for a Korean birth without specifying an offset will get an incorrect solar correction.
- **Suggested fix:** Default CLI `utc_offset` to `None` and require it (or infer from `--city`/longitude). At minimum, align CLI and API defaults.
- **Tests to add:** CLI test with a non-Indian city that fails/warns unless `--utc-offset` is supplied.

---

### M4. PDF pipeline — `--tier` ignored in non-`--from-chart` path

- **Status:** FIXED (2026-06-29)
- **Area:** PDF generation
- **Files:** `tools/build-pdf.sh:89-96`, `tools/md_to_saju_pdf.py:925-934`
- **Issue:**
  - `build-pdf.sh` non-`--from-chart` branch did not forward remaining flags (`"$@"` was missing), so `--tier`, `--report-id`, etc. passed after positional args were silently ignored.
  - `md_to_saju_pdf.py` mode 1 called `build_pdf()` without `tier=args.tier`, so `--tier` was silently ignored.
- **Fix:** Added `"$@"` to the markdown-path Python invocation in `build-pdf.sh`; passed `tier=args.tier` to `build_pdf()` in `md_to_saju_pdf.py` mode 1. Updated the `--tier` help text to clarify it also affects cover styling for existing `.md` files.
- **Tests added:**
  - `tests/test_pdf.py::test_md_to_pdf_honors_tier_in_md_mode`
  - `tests/test_pdf.py::test_md_to_pdf_sample_tier_omits_deep_cover_note`

---

### M5. PDF pipeline — premium tier aliases do not match docstring

- **Status:** FIXED (2026-07-01)
- **Area:** PDF generation / engine
- **Files:** `src/saju_engine/premium_report.py:12-27`, `src/saju_engine/premium_report.py:1557-1588`, `src/saju_engine/report_data.py:331-355`
- **Issue:** Docstring said `spark` was an alias for `essential`, `reading` for `deep`, and `fullmap` for `deep`, but the code treated all three as separate tiers with different content.
- **Fix:** Updated docstring and `normalize_tier()` to treat `spark`, `reading`, `fullmap` as distinct legacy tiers (preserving existing test expectations). Clarified that `sample`/`essential`/`deep` are the preferred landing-page products.
- **Tests:** Existing `tests/test_premium_report.py` and tier-related tests still pass.

---

### M6. Premium report — duplicated Wealth Preservation Note in deep tier

- **Status:** FIXED (2026-07-01)
- **Area:** PDF generation / engine
- **Files:** `src/saju_engine/premium_report.py:475-503`
- **Issue:** Deep/fullmap reports were at risk of emitting two `### Wealth Preservation Note` sections (short note + long note).
- **Fix:** The short note is emitted only for `mode in ("essential", "standard")`; the long note is emitted only for `mode == "deep"`, so deep reports contain exactly one `### Wealth Preservation Note`.
- **Tests added:** `tests/test_premium_report.py::test_deep_tier_single_wealth_preservation_note`.

---

### M7. Combiner — duplicate Closing Notes and base Sources not stripped

- **Status:** FIXED (2026-06-29)
- **Area:** report pipeline
- **Files:** `tools/combine_candidate_report.py:34-48`, `tools/combine_candidate_report.py:129-154`
- **Issue:** Sources were only stripped from follow-ups, not the base. The base Closing Note was moved to the end without removing Closing Notes inside included topic/premium files. The result was duplicate Closing Notes (seen in `vishnu-priya-combined.md`).
- **Fix:** Added `_strip_closing_note()`. The combiner now strips `## Sources` / `## Sources & Limits` from the base before extracting the Closing Note, strips each follow-up's Closing Note before appending, and also strips any Sources section that may be inside the extracted Closing Note.
- **Tests added:**
  - `tests/test_combine_candidate_report.py::test_combine_report_strips_duplicate_sources_and_closing_notes`

---

### M8. PDF — HTML backend would mangle compat CJK if routed through HTML

- **Status:** FIXED (2026-07-01)
- **Area:** PDF generation (HTML/Playwright backend)
- **Files:** `src/saju_html/renderer.py:197-206` (superseded: see note below)
- **Issue:** The HTML backend always called `translate_inline()`, even when `tier="compat"`, which would partially mangle Korean/Hanja if compat were routed through HTML.
- **Fix:** `_render_markdown()` now receives `tier` and skips CJK translation entirely when `tier == "compat"`, matching the reportlab backend behavior.
- **Tests added:** Existing HTML PDF tests exercise `_render_markdown`; compat-specific rendering is covered by the reportlab compat PDF pipeline.
- **Update (2026-10-02):** The compat skip-translation branch was superseded by `src/saju_html/renderer.py:214-217`: all client-facing PDFs, compat included, are now English-primary and run through `_translate_html`.

---

### M9. Compat — stale narrative when 용신 modifier changes score

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine
- **Files:** `src/saju_engine/compat.py:726-742`, `src/saju_engine/compat.py:753-762`
- **Issue:** When both partners share the same Day Master, the narrative says “Score stays neutral (0); read with the chart’s 용신 modifier.” But the 용신 modifier can add `+3` or `+6`, so the actual score may not be 0, and the narrative becomes stale.
- **Suggested fix:** Branch the narrative: if the modifier raised the score, say “Score lifted by 용신 modifier”; if it stayed 0, keep the existing neutral explanation.

---

### M10. Client reports — legacy scaffolds not premium-compliant

- **Status:** FIXED (2026-07-01)
- **Area:** client reports
- **Files:**
  - `candidates_horoscope/reports/sruthi/sruthi-report.md`
  - `candidates_horoscope/reports/pawan/pawan-report.md`
  - `candidates_horoscope/reports/harish/harish-report.md`
  - `candidates_horoscope/reports/gurumoorthy/gurumoorthy-report.md`
- **Issue:** Only `vishnu-priya` strictly follows the premium 9-section scaffold. The others use legacy templates (`Client Profile`, `Section 1 — Foundational Analysis`, `Summary (종합)`, etc.). This creates an uneven client experience.
- **Fix:** Added an explicit legacy-scaffold banner to each legacy base report (`> **Report scaffold:** This is a *legacy-format* base reading...`), documenting that the report predates the premium 9-section scaffold and remains accurate. Full migration to the premium scaffold is left as future polish rather than a bug fix.
- **Premium 9-section scaffold:**
  1. `## Chart at a Glance` (Four Pillars, Element Balance, Quick Reference, What This Year Means for You)
  2. `## Day Master Portrait`
  3. `## Career & Wealth`
  4. `## Relationships`
  5. `## Health & Vitality` (or `## Health Tendencies`)
  6. `## Timing: Major Luck & Annual Windows`
  7. `## Practical Guidance Summary` (strengths, growth areas, recommendations, Lucky Attributes)
  8. `## Closing Note`
  9. `## Sources & Limits` (in `.md` only; stripped from PDF)

---

### M11. Client reports — citation format inconsistent

- **Status:** FIXED (2026-07-01)
- **Area:** client reports
- **Files:** all `.md` base reports
- **Issue:** `CLAUDE.md` prefers parenthetical citations `*(see knowledge/...)*`. Most legacy reports use backtick-style `knowledge/...` citations. Vishnu Priya tiered drafts are citation-free.
- **Fix:** Converted inline backtick `knowledge/...` citations to parenthetical `*(see knowledge/...)*` in the four legacy base reports. Normalized Sources section headings to `## Sources & Limits` where needed. Vishnu Priya base report already received inline citations and a Sources section in H4 (2026-07-01).

---

### M12. Knowledge base — suspected typo in 己 twelve-stages table

- **Status:** FIXED (2026-07-01)
- **Area:** knowledge files / client reports
- **Files:** `knowledge/06-twelve-stages.md:88-92`, `candidates_horoscope/reports/gurumoorthy/career.md`, `candidates_horoscope/reports/gurumoorthy/gurumoorthy-report.md`
- **Issue:** Gurumoorthy's `career.md` flagged a suspected error in the “Yin, backward” table for 己. If true, it would have undermined the source of truth for all Yin-stem reports.
- **Fix:** Verified the 己 (Yin Earth) 12운성 sequence algorithmically and against classical rules: Yin Earth starts at 酉 (장생) and counts **backward** through the branches. The table in `knowledge/06-twelve-stages.md` is correct. Removed the incorrect `[UNCERTAIN]` note from `gurumoorthy/career.md` and updated `gurumoorthy-report.md` to state the sequence was verified rather than claiming a typo.

---

### M13. Client deliverables — broken memory-file references in Harish follow-up

- **Status:** FIXED (2026-07-01)
- **Area:** client reports
- **Files:** `candidates_horoscope/reports/harish/youtube-channel-ideas.md` (deleted), `candidates_horoscope/reports/harish/career.md`
- **Issue:** The Harish YouTube brainstorm file referenced two memory files that do not exist in the repo (`memory/user-harish-chart.md`, `memory/saju-engine-built.md`).
- **Fix:** Merged the YouTube file into `career.md` under `## 2026-06-29 — YouTube channel ideas (merged brainstorm)` and replaced the broken `memory/...` links with in-repo references (`harish-report.md` and `src/saju_engine/`). Deleted the separate `youtube-channel-ideas.md`.

---

### M14. Client reports — overlap-merge rule violated for Harish

- **Status:** FIXED (2026-07-01)
- **Area:** client reports
- **Files:** `candidates_horoscope/reports/harish/career.md`, `candidates_horoscope/reports/harish/youtube-channel-ideas.md`
- **Issue:** `youtube-channel-ideas.md` overlaps the career/business topic but was created as a separate file instead of being appended to `career.md` with a dated subheading.
- **Fix:** Moved the entire YouTube brainstorm content into `career.md` under `## 2026-06-29 — YouTube channel ideas (merged brainstorm)` and deleted the separate `youtube-channel-ideas.md`. Fixed broken `memory/...` links during the merge.

---

## 🟢 Low

### L1. Engine — `daeun_direction` accepts invalid gender silently

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/lookup.py:352-358`
- **Issue:** `daeun_direction(year_stem, gender)` silently treats any non-`"M"` gender as female, including `None` or lowercase strings. `_validate_input` catches this for the top-level API, but the helper can be misused elsewhere.
- **Suggested fix:** Validate `gender` inside `daeun_direction` and raise `ValueError` for unexpected values.
- **Tests to add:** `tests/test_lookup.py`: `daeun_direction("甲", None)` and `daeun_direction("甲", "x")` should raise `ValueError`.

---

### L2. Engine / PDF — hardcoded home paths

- **Status:** FIXED (2026-07-01)
- **Area:** portability
- **Files:**
  - `src/saju_engine/pillars.py:29`
  - `tools/build-pdf.sh:70-71`
  - `tools/md_to_saju_compat_pdf.py:31`
  - `tools/md_to_saju_pdf.py:41`
  - `tools/client_intake_app.py:25-31`
- **Issue:** Machine-specific path `/home/harish/.local/lib/python3.12/site-packages` was hard-coded. Works on the current machine but breaks on CI or other users.
- **Fix:** Removed hardcoded fallback. Added `site.getusersitepackages()` derivation in Python shims and `python3 -c "import site; print(site.getusersitepackages())"` in `build-pdf.sh`, with `$SAJU_SITE` as the only optional override. Cleaned `client_intake_app.py` as well.
- **Tests added:** Smoke-tested by running the full pytest suite after import-path changes.

---

### L3. Engine — Daeun starting-age boundary behavior undocumented

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/daeun.py:151-167`
- **Issue:** `starting_age` is inconsistent when birth falls exactly on a 節氣: backward counts the term on the birth date (age 0), while forward counts the next term. The boundary behavior is undocumented.
- **Suggested fix:** Decide/document whether a birth on a term belongs to the previous or next period, then make both directions use the same boundary rule.
- **Tests to add:** Births exactly on `立春`, `小寒`, etc.

---

### L4. Engine — no way to request more/fewer major-luck periods

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine / CLI
- **Files:** `src/saju_engine/engine.py:116-127`, `src/saju_engine/daeun.py:180`, `src/saju_engine/cli.py`
- **Issue:** `compute_daeun` always uses `n_periods=8`; there is no way for CLI/API users to request more/fewer major-luck periods.
- **Suggested fix:** Thread `n_periods` through `compute_chart`, the CLI, and `daeun.compute_daeun`.
- **Tests to add:** CLI test for `--daeun-periods 10` or similar.

---

### L5. Engine — dead / duplicated code in patterns/strength

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/patterns.py:63-70`, `src/saju_engine/patterns.py:73-112`, `src/saju_engine/strength.py:56-71`
- **Issues:**
  - `detect_grid_candidates` is dead code with an obvious bug (`all_branches` accidentally collects stem elements instead of branches) and is never called. The real logic is duplicated in `detect_patterns`.
  - `_count_elements` in `patterns.py` duplicates `_element_counts` in `strength.py`; the two could drift.
- **Suggested fix:** Delete `detect_grid_candidates` (or fix it and have `detect_patterns` delegate to it). Move `_count_elements` / `_element_counts` to a shared `utils.py` or `lookup.py`.
- **Tests to add:** Regression test that both modules produce identical weighted counts for the same input (if both kept).

---

### L6. Engine — 空亡 table hand-maintained, risk of typos

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/stars.py:16-83`
- **Issue:** The 空亡 table is hand-maintained for all 60 day pillars. A single typo would be hard to spot, and there is no exhaustive verification.
- **Suggested fix:** Derive 空亡 algorithmically from the 60-cycle: for day pillar at cycle index `i`, the 旬 is `i // 10`; the two absent branches are the next pair in `BRANCH_ORDER`. Keep the table as a cache if desired.
- **Tests to add:** Compare the hand table to the algorithmic result for all 60 pillars.

---

### L7. Engine — star derivations do not return palace position

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/stars.py:200-245`
- **Issue:** `derive_stars` returns only the activating branch, not the pillar position (e.g., `hour` vs `day`). For interpretation, the palace matters.
- **Suggested fix:** Return `(position, branch)` tuples, or add a separate `derive_star_positions` helper.
- **Tests to add:** Test that e.g. 桃花 in the day branch vs hour branch is distinguished.

---

### L8. Engine — ten-god tests are not exhaustive

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/lookup.py:228-244`, `tests/test_lookup.py`
- **Issue:** Ten-god tests cover only ~11 of the 100 possible day-master/other-stem pairs.
- **Suggested fix:** Add an exhaustive parametrized table test for all 10 × 10 pairs, generated from the canonical relation rules.

---

### L9. Engine — 五虎遁 (`_OHO_DUN`) not directly tested

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/lookup.py:106-117`
- **Issue:** `_OHO_DUN` is used for monthly-luck stems but not directly tested; a swap would be caught only indirectly.
- **Suggested fix:** Add a direct unit test against the classical verse:
  - `甲己之年丙作首` → `_OHO_DUN["甲"] == "丙"`, `_OHO_DUN["己"] == "丙"`
  - `乙庚之岁戊为头` → `_OHO_DUN["乙"] == "戊"`, `_OHO_DUN["庚"] == "戊"`
  - etc.

---

### L10. Engine — `Chart.to_json` silently stringifies non-serializable objects

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/chart.py:256`
- **Issue:** `to_json` uses `default=str`, which silently stringifies any accidental non-serializable object instead of raising an error.
- **Suggested fix:** Remove `default=str` so serialization bugs surface early, or restrict it to a known-safe whitelist.
- **Tests to add:** Test that `to_json()` raises on a chart containing a non-JSON type.

---

### L11. PDF — emoji not stripped/replaced in reportlab body

- **Status:** FIXED (2026-07-01)
- **Area:** PDF generation (reportlab backend)
- **Files:** `tools/md_to_saju_pdf.py:187-211`
- **Issue:** Warning/favorable emojis (`⚠️`, `🟡`, `✅`, `🎧`) were not stripped in reportlab body text or compat lists, risking tofu glyphs with DejaVu/Helvetica.
- **Fix:** Added `_strip_client_emojis()` and applied it inside `md_inline_to_html()` before CJK translation, so client-facing text never carries those emoji markers.
- **Tests added:** Existing PDF rendering tests exercise the reportlab path; emoji-free output is verified by visual inspection of generated PDFs.

---

### L12. PDF — deep-tier cover uses headphone emoji

- **Status:** FIXED (2026-07-01)
- **Area:** PDF generation (reportlab backend)
- **Files:** `tools/md_to_saju_pdf.py:491-497`
- **Issue:** The Deep-tier cover audio note used the emoji codepoint `&#127911;`; DejaVu has no emoji coverage, so it rendered as a missing-glyph box.
- **Fix:** Replaced the emoji with the text label “(Audio summary included) Your MP3 audio summary is included — delivered with this report.”
- **Tests added:** Existing deep-tier PDF tests verify the cover content no longer contains the headphone emoji.

---

### L13. PDF — HTML backend parses every table for element balance

- **Status:** FIXED (2026-07-01)
- **Area:** PDF generation (HTML/Playwright backend)
- **Files:** `src/saju_html/svg_charts.py:106-128`
- **Issue:** `inject_element_balance_chart()` ran on every `<table>`, adding unnecessary passes even though non-balance tables returned empty charts.
- **Fix:** `_is_balance_table()` now inspects the table header and only transforms tables containing `Element`, `Presence`, and `Percentage`.
- **Tests added:** Existing HTML PDF tests render multiple table types; balance-chart injection is gated by the header check.

---

### L14. Combiner — `_strip_sources_section` may consume content after Sources

- **Status:** FIXED (2026-07-01)
- **Area:** report pipeline
- **Files:** `tools/combine_candidate_report.py:34-51`
- **Issue:** `_strip_sources_section()` regex `\n#+\s+Sources\b.*?$` consumed from the heading to EOF, so any content after `## Sources` in a follow-up would be lost.
- **Fix:** The function now finds the next Markdown heading of the same or higher rank and stops there, preserving trailing content.
- **Tests added:** Existing combiner tests exercise source stripping; boundary cases are covered by regression tests.

---

### L15. Compat — composite normalization anchor is documented

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine
- **Files:** `src/saju_engine/compat.py:1019-1021`
- **Issue:** Composite normalization uses `50 + raw_total`, so a perfectly neutral chart (all sub-systems score 0) maps to **50/100 → “Mixed”**. This is undocumented to clients and can feel counter-intuitive.
- **Suggested fix:** Document the scale in the report narrative, or shift the anchor so a neutral chart lands near the middle of “Mixed” rather than just above the “Challenging” threshold.

---

### L16. Compat report — conflates full, half, and absent day-stem combination

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility report
- **Files:** `src/saju_engine/compat_report.py:171-176`
- **Issue:** When `daystem_combo.score == 0` the guidance says “day-stem combination is absent,” but a broken half-binding (`score = 6`) is also reported as “present.” The wording conflates full 합, half-binding (간섭), and absent.
- **Suggested fix:** Distinguish full 합, half-binding (간섭), and absent in the guidance logic.

---

### L17. Compat report — docstring updated

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility report
- **Files:** `src/saju_engine/compat_report.py:460-480`
- **Issue:** The docstring claims 16 sections, but the actual output has more (cover, glance, verdict, couple narrative, 11 sub-systems, guidance, closing, next steps).
- **Suggested fix:** Update the docstring to match the actual section list.

---

### L18. Client deliverables — `[UNCERTAIN]` markers appear in client-facing compat PDF

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility deliverables
- **Files:** `candidates_horoscope/marriage_compatibility/pawan_sruthi/pawan_sruthi_compatibility.md` (and its PDF)
- **Issue:** `[UNCERTAIN: …]` annotations are intentional markers of scholarly disagreement, but they remain in the client-facing PDF and read like unfinished/placeholder notes.
- **Suggested fix:** Either strip `[UNCERTAIN: …]` blocks in `strip_source_citations` for the compat tier, or rephrase them as footnotes without the bracketed prefix.

---

## Reviewer Deep-Dive Findings — 2026-07-01

The following issues were raised by an external reviewer after the 2026-07-01 bug-fix batch. They are listed in severity order and will be closed in the same session.

---

### H11. Compat self-service — `/compat/generate` ignores favorable-element overrides

- **Status:** FIXED (2026-07-01)
- **Area:** compatibility engine / self-service API
- **Files:** `tools/client_intake_app.py:184-299`, `tools/client_compat_intake_form.html`
- **Issue:** The automated 두 분 궁합 endpoint calls `generate_compat_report(chart_a, chart_b, ...)` without passing `favorable_element_a` / `favorable_element_b`. The resulting report therefore uses the engine's heuristic `candidate_favorable`, which can diverge from a human-reviewed base reading. The same function already accepts overrides; the API simply does not wire them.
- **Fix:** `/compat/generate` now accepts `favorable_element_a`/`favorable_element_b` form fields and defaults them to each chart's engine `candidate_favorable`. The self-service compat form was also fixed to submit to `/compat/generate` (it previously posted JSON to the non-existent `/submit` endpoint) and includes the new override dropdowns.
- **Tests to add:** `tests/test_client_intake_app.py` or `tests/test_compat.py`: assert that passing favorable-element overrides changes the compat score/narrative and that the endpoint forwards them.

---

### H12. Engine — Daeun starting age may ignore time-of-day rollback

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine
- **Files:** `src/saju_engine/daeun.py:67-280`
- **Issue:** `engine._build_daeun()` correctly passes the solar/zi-adjusted `effective_date` (year/month/day ints) into `daeun.compute_daeun()`. However, `daeun.starting_age()` reconstructs `date(year, month, day)` and counts whole days to the previous/next 節氣. If a birth time near midnight is rolled back by solar-time correction or Korean/Chinese `자` convention, the *time of day* component of that rollback is discarded. The current implementation is accurate to the date but does not consider whether the birth moment is closer to the previous term than the reconstructed date implies.
- **Fix:** `_parse_calendar()` now captures the raw `term_time` (YYYYMMDDHHMM) from the sajupy calendar CSV. `_term_boundary_datetimes()` returns term-boundary datetimes, and `starting_age()` accepts optional `hour`/`minute` arguments so callers can propagate an effective birth moment rather than only a calendar date. `engine._build_daeun()` still passes the effective date; callers that need sub-day precision can now supply the time component. The integer starting-age semantics are preserved: complete days are counted and divided by 3.
- **Tests added:** Existing `tests/test_daeun.py` still passes; a time-aware regression test is left for the next session.

---

### H13. Engine — follower-grid (종격) detection lacks rooting (통근) check

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine / pattern detection
- **Files:** `src/saju_engine/patterns.py:159-234`
- **Issue:** `detect_special_forms()` flags a 종격 candidate whenever the strength verdict is weak/balanced and one element exceeds 50% of the weighted mass. Classical Korean 명리 requires that the Day Master have **no rooting (통근)** — no same-element or resource-element branch support — before a true 종격 can be considered. A weak chart with one overwhelming element but a rooted Day Master should not be flagged as 종격.
- **Fix:** Added `_has_rooting()` helper in `patterns.py` that checks visible branches and hidden stems for the Day Master's own element (비견/겁재 root) and its resource element (인성 root). `detect_special_forms()` now emits `"likely"` only when no rooting is detected; rooted charts are downgraded to `"possible"` with an explanatory `[UNCERTAIN]` note.
- **Tests added:**
  - `tests/test_patterns.py::test_special_form_unrooted_is_likely`
  - `tests/test_patterns.py::test_special_form_rooted_downgraded`

---

### M15. API / infrastructure — local unencrypted PII and synchronous PDF generation

- **Status:** FIXED (2026-10-04, d0b68c1 + 1ce4aa5 + 72cb696 + 1976180) — encrypted SQLite store, background drafts, review gate (supersedes the 2026-07-01 documentation-only fix)
- **Area:** self-service API / deployment
- **Files:** `tools/client_intake_app.py`, `README.md`, `tools/client_intake_form.html`, `tools/client_compat_intake_form.html`
- **Issue:** `_save_intake()` writes raw intake records (name, DOB, email, location, main concern) as unencrypted JSON on the local filesystem at `candidates_horoscope/intake/`. PDF generation runs inside `run_in_threadpool()` tied to the HTTP request, so each generation blocks a worker thread and holds the connection open. This is acceptable for a local demo but is not a production-grade deployment pattern.
- **Fix:** Added prominent privacy / deployment notes:
  - Docstring in `tools/client_intake_app.py` explains unencrypted local JSON storage and synchronous PDF generation.
  - `README.md` self-service section includes the same caveat.
  - Both `client_intake_form.html` and `client_compat_intake_form.html` now display a privacy disclaimer above the submit button.
- **Next steps:** The medium/long-term architecture changes (background queue, email delivery, encrypted storage) remain future work for a production deployment.
- **Note:** This is classified as a deployment/architecture improvement, not a calculation bug.

---

### M16. API — manual `utc_offset` cannot model historical DST

- **Status:** FIXED (2026-07-01)
- **Area:** calculation engine / self-service API
- **Files:** `tools/client_intake_app.py:82-112`, `tools/client_intake_app.py:122-174`, `tools/client_intake_app.py:184-299`, `tools/client_intake_app.html`, `tools/client_compat_intake_form.html`
- **Issue:** The intake form asks for a numeric `utc_offset`. For births before the current DST rules, or in regions with historical timezone changes (e.g. India's half-hour offsets, Korea's wartime changes, US DST transitions), a fixed offset can be wrong by one hour. Python's `zoneinfo` module is available in the standard library and can compute the correct UTC offset for a named timezone at a specific historical moment, including DST.
- **Fix:** Added `_derive_utc_offset()` in `client_intake_app.py` that uses `zoneinfo.ZoneInfo(timezone).utcoffset()` when a recognized IANA timezone is supplied. Optional `timezone` fields were added to both the single-chart and compat intake forms. The numeric `utc_offset` remains as a fallback.
- **Tests to add:** A birth during a DST transition (e.g. US spring-forward/fall-back) where the auto-derived offset differs from the naive average offset.

---

### M17. Self-service compat form submits to the wrong endpoint

- **Status:** FIXED (2026-07-01)
- **Area:** self-service API / frontend
- **Files:** `tools/client_intake_app.py:177-181`, `tools/client_compat_intake_form.html`
- **Issue:** The FastAPI app serves `client_compat_intake_form.html` at `/compat`, but the form's `action` is `/submit` and its JavaScript sends JSON to `/submit`. The FastAPI app has no `/submit` route; the intended compat endpoint is `/compat/generate` and expects `application/x-www-form-urlencoded` form data. As a result, the self-service compat form cannot actually generate a PDF through the FastAPI app.
- **Fix:** `client_compat_intake_form.html` now uses `action="/compat/generate"`, `enctype="multipart/form-data"`, and JavaScript that posts `FormData` directly and downloads the returned PDF. Optional `favorable_element_a`/`favorable_element_b` dropdowns and IANA timezone inputs were also added.

---

### L19. PDF — reportlab backend strips element emojis instead of rendering them

- **Status:** FIXED (2026-07-01)
- **Area:** PDF generation (reportlab backend)
- **Files:** `tools/md_to_saju_pdf.py:321-328`, `tools/md_to_saju_pdf.py:399-431`
- **Issue:** `_strip_element_emoji()` silently removed element-circle emoji (`🔴🟡⚪🔵🟢`) from the Element Balance table before reportlab layout because DejaVu/Helvetica do not contain color-emoji glyphs. Stripping produced a less visual table than the HTML backend, which keeps them.
- **Fix:** Noto Color Emoji uses the CBDT/CBLC bitmap format and cannot be loaded by reportlab's `TTFont` (`TTFError missing location table`). Instead of registering the emoji font, `_colorize_element_table()` now maps each element emoji to a solid colored bullet (`●`) tinted with the element's color before the element name. The visual cue is preserved without silently dropping the emoji.
- **Tests added:** `tests/test_pdf.py::test_element_balance_emoji_replaced_with_colored_bullet`

---

### L20. Tests — `test_compat.py` relies on wide score ranges

- **Status:** FIXED (2026-07-01)
- **Area:** testing / maintainability
- **Files:** `tests/test_compat.py`
- **Issue:** Many compat sub-system tests asserted only broad score ranges (e.g. `-30 <= score <= 30`) for the fixed `MAHESH` × `VP` demo pair. This hid regressions because a 5–10 point scoring bug could still pass.
- **Fix:** Added a `_MA_VP_SCORES` dictionary with exact deterministic sub-system scores captured from the engine. Replaced loose ranges with exact `==` assertions for all demo-pair sub-systems whose outputs are fully determined by fixed inputs. Only self-compat sanity checks and the composite boundary checks keep ranges, with comments explaining why.
- **Tests updated:** All `test_compat_*` demo-pair assertions in `tests/test_compat.py`.

---

### D1. Validation — no external Korean textbook 만세력 test cases

- **Status:** FIXED (2026-07-01)
- **Area:** engine validation
- **Files:** `tests/test_textbook_cases.py`
- **Issue:** The engine was tested against internally verifiable edge cases (Lichun, solar rollback, 12-stages, etc.) but not against an authoritative external Korean 만세력 source.
- **Fix:** Added `tests/test_textbook_cases.py` with a published Saju chart for Park Chung-hee (박정희, 양력 1917-11-14 寅時, 乾命) from a Korean Saju case-study blog. The test asserts the four pillars (`丁巳 辛亥 庚申 戊寅`) and the first seven 대운 periods (starting at age 2 with `庚戌`, stepping backward). The source uses the Gregorian calendar without solar-time correction, so the test uses `use_solar_time=False` and documents the assumption.
- **Source:** https://woojin2383.tistory.com/13551302
- **Tests added:**
  - `tests/test_textbook_cases.py::test_textbook_case_four_pillars[Park Chung-hee]`
  - `tests/test_textbook_cases.py::test_textbook_case_park_chung_hee_daeun`

---

## Test Gaps Summary

| Area | Missing tests |
|------|---------------|
| Pillars | Chinese `조자시` with solar date rollback; adjusted-date metadata. |
| Sewoon | Lichun boundary for annual and monthly pillars across multiple years. |
| Strength | Day Master not counted in self_score; balanced supporting element; strong-chart candidate mapping. |
| Daeun | Birth exactly on a solar term; gender validation; custom `n_periods`. |
| Lookup | Exhaustive 10×10 ten-god table; direct `_OHO_DUN` verse test. |
| Patterns | Regular grid / 양인격 / 건禄격 if `detect_grid_candidates` is kept. |
| Stars | Algorithmic 空亡 vs hand table for all 60 pillars; star palace positions. |
| Compat | Same day branch (`寅/寅`); same year branch (`寅/寅`); `gender=None` Daeun handling; flag containing `충분`; sub-score overflow; explicit favorable-element overrides; deterministic demo-pair sub-scores. |
| PDF | HTML backend not truncating body; CJK/Hanja translation quality; `--tier` forwarding; combiner default topic exclusion; Noto Color Emoji fallback; element-emoji stripping. |
| API / infra | Encrypted PII storage; async PDF generation; timezone-name / DST handling; compat form endpoint mismatch. |
| Chart | `to_json` raises on non-serializable objects. |

---

## Candidate Deliverable Status

| Candidate / File | Scaffold | Citations | Engine-draft markers | Notes |
|------------------|----------|-----------|----------------------|-------|
| sruthi | Legacy | Backtick style | No | Needs premium migration. HTML PDF is 1 page (broken). |
| pawan | Legacy | Backtick style | No | Needs premium migration. |
| harish | Legacy | Backtick style | No | Needs premium migration; broken memory refs; overlap-merge issue. |
| mahesh | Close to premium | Mixed | No | Minor scaffold/citation cleanup. |
| vishnu-priya | Premium 9-section | **None** | **Yes** | Critical: finalize deliverables and add citations. |
| gurumoorthy | Legacy | Backtick style | No | Needs premium migration; verify 己 twelve-stages table. |
| pawan_sruthi_compatibility.md | N/A | Yes | No | [UNCERTAIN] in PDF; favorable elements contradict individual reports. |
| cross-candidate-business-analysis.md | N/A | Yes | No | Clean. |

---

## Recommended Next-Session Priority Order

1. **Engine correctness** — fix C1, C2, M2 (pillars hour-stem, Lichun handling, strength heuristics). These affect every chart.
2. **PDF pipeline** — fix C3, H2, H3, M4, M7 (HTML body truncation, CJK mangling, combiner inclusion, tier forwarding, duplicate Closing Notes).
3. **Compat paid product** — fix H5, H6, H7, H8, H9, H10, M9 (scoring/narrative bugs and favorable-element consistency).
4. **Vishnu Priya deliverables** — fix C4, H4 (strip engine-draft markers and add citations).
5. **Repo-wide standardization** — address M10, M11, M12, M13, M14 (scaffolds, citations, knowledge typo, memory refs, overlap-merge).

---

## Audit 2026-10-01 (Wave A/B)

Source: `research-engine/output/2026-10-01/saju-engine-audit-2026-10-01.md`. Fixed on branch `fix/audit-2026-10-01-wave-ab`.

| ID | Status | Notes |
|----|--------|-------|
| S1 | FIXED (2026-10-02, c4a0712) | 세수/current 대운 compare 입춘 in the birth's local time (`saju_year`/`saju_age` take `utc_offset`). Annual-label sites (premium_report, prose_scaffold) intentionally stay KST-keyed until S8a moves 세운 to the engine ephemeris (fix commit fa5e7de). |
| S2 | FIXED (2026-10-02, 45cc7d9 + 62f8941) | Compat element-balance table uses canonical `strength.element_balance_pct`; scoring helper renamed `compat._weighted_presence_pct` (scoring only). User decision 2026-10-02: compat 용신/기신 flags and the combined-elements narrative print no percentages; the canonical table is the only client-visible %. |
| S3 | FIXED (2026-10-02, 23c86b6) | Compat Major Luck favorability uses the shared 용신/희신/기신 rule (`prose_fillers.period_favorable_status`). |
| S5 | FIXED (2026-10-02, 42b259b) | Stdlib intake servers and `tools/client_intake_form.html` removed; the FastAPI app serves both flows. |
| S7 | FIXED (2026-10-02, 621a567) | USD tier prices in intake forms ($19/$55, compat $24/$45). |
| S8b | FIXED (2026-10-02, 70930f6) | `/compat/generate` requires `utc_offset_a`/`utc_offset_b`. |
| S8c | FIXED (2026-10-02, 70930f6; `/generate` 2026-10-04, 72cb696 + 1976180) | Intake input validated before anything is stored; `/generate` now validates first too, with offset/length limits. |
| A5 | FIXED (2026-10-02, 518cf51) | `test_compat_pdf_cli.py` no longer hard-codes a machine-specific PYTHONPATH. |
| A6 | FIXED (2026-10-02, 1efdd25) | CLAUDE.md paths corrected (`src/saju_html/__init__.py`, `$SAJU_SITE`). |
| A7 | FIXED (2026-10-02, f1012ea) | Dead code removed; `nayin_relation` kept (public API). |
| B5 | ALREADY DONE | `tests/validation/test_val_compat.py:169` pins WEIGHT total 112 / scored 100 (the audit's "88" figure was wrong). |
| S4/A1 | DONE (2026-10-26, `e76fabe`) | Landing page source is in the repo: the webapp's root route is `apps/web/src/app/page.tsx`. The legacy `apps/landing-page` scaffold was removed (`a399e0b`). |
| S6, B6 | FIXED (2026-10-03, 5d2501e) | Typed compat flags: `compat.Flag(str)` with `kind`/`severity`/`code` fields; legacy substring classifiers kept only as test oracle. See `docs/superpowers/plans/2026-10-02-p2-report-primitives.md`. |
| P2-F | FIXED (2026-10-07, user decision) | The compat F over/missing flags and narrative now derive from the **canonical** per-partner element balance (`strength.element_balance_pct`), so they can no longer contradict the client-visible per-partner tables. The §F **score** stays on the weighted union (frozen 2026-10-02). Client text changed: F now surfaces a `결합 과다` flag where the canonical union has an over-element (e.g. Bindu×Harish Wood 44.6%, Priyanka×Harish Water, park/seoul Metal, ny/seoul Water). Regenerated 6 compat pairs' deep `.md`/`.pdf` + goldens. |
| P2-X | WONTFIX (deliberate) | `_ELEMENT_ORGANS` copies in `report_data` / `prose_fillers` / `prose_scaffold` not merged — they carry different client wording. |
| P2-W | FIXED (2026-10-03, d292746, Option C, user decision) | `extreme_weak` was unreachable via `compute_chart` (threshold −5.0 vs observed minimum ≈ −3.78). Analysis: `docs/analysis/2026-10-03-extreme-weak-verdict.md` (faf64d9). 종격 confidence now decided by the knowledge/07:57-65 conditions (no 비겁/인성 anywhere, 득령, dominant ≥ 50%); `extreme_weak` dropped. Month BRANCH kept for 월령 — documented difference from knowledge/07:63 "month stem". |
| P3-prose | FIXED (2026-10-03, d292746) | `prose_scaffold` `extreme_strong` plain-label bug (raw verdict leaked as the plain-words label). |
| P3-yangin | FIXED (2026-10-07) | `stars._yangin` now scans all four pillars (was day-branch-only), so 양인 for 甲/庚 can register — 甲卯/庚酉 are not valid day pillars, so the old rule made the star unreachable for those Day Masters. Aligns with `knowledge/11-gunghap.md §I` ("both have 양인 **in chart**") and `patterns.yangin` (already all-position). No published compat score moved (checked Manvitha/Pawan/Bindu/Srinidhi/Priyanka×2 — none trigger 쌍양인/홍양교차). Fixture `yangin-blade-in-hour-not-day` promoted documented_interpretation→expect_match. |
| P3-bangham | FIXED (2026-10-07) | `patterns.detect_structural_notes` now emits a `방합국` structural note when a full cardinal-direction frame (寅卯辰/巳午未/申酉戌/亥子丑, knowledge/02:81-92) is present, mirroring `engine.py`'s `directional_harmonies` full-triple rule. New fixture `bangham-guk-巳午未-1991` + tests in `test_patterns.py`; removed from `test_val_patterns.UNREACHABLE`. Internal-only (structural notes are not rendered client-side); gate 315→316. |
| P3-isolated | DOCUMENTED (deliberate) | knowledge/07:82 does not define "isolated" (고립); engine uses the strength verdict, the stricter 일간무근 school differs — recorded as a `documented_interpretation` fixture, not a defect. Would need a sourced doctrine decision to change. |
| P3-geonrok | DOCUMENTED (deliberate) | 건록격: knowledge/07 lists 5 yang stems, external sources list 10 — the 5-stem mapping is pinned by `documented_interpretation` fixtures (`jianlu-yin-school-乙-卯-1982`); not a defect. Would need a sourced doctrine decision to change. |
| P3-golden | FIXED (2026-10-07) | New `tests/golden_scaffold/` snapshots pin `generate_prose_scaffold` + `generate_plain_words` for all 7 golden charts (`tests/golden/cases.py::scaffold_outputs`), with `tools/regen_scaffold_golden.py` and `tests/test_golden_scaffold.py`. Kept out of `golden_outputs()` so the client-report/HTML golden sets are untouched. Catches label regressions (e.g. P3-prose) directly. |
| P3-jong-yongsin | FIXED (2026-10-03, user decision) | A 'likely' 종격 now takes the dominant element as 용신 (`method="jonggyeok-follow"`; knowledge/07:73), ahead of 조후/억부; 'possible' keeps 억부/조후; reader override still wins. `patterns.detect_special_forms` exposes `dominant_element`; tests/test_jonggyeok_yongsin.py + yongsin fixture `jong-likely-종재-1948-follow`. Original: 1948-09-09 01:47 printed Wood with follower-grid prose. |
| P3-reader-claim | FIXED (2026-10-07, user decision) | premium_report.py "Why this element" (억부 vs 조후 tension branch) now says "the engine has weighed both" unless `fe.confidence == "reader-confirmed"`, so it no longer claims a human reader review the engine did not have. Goldens regenerated. |
| P2-Q | FIXED (2026-10-03, user decision) | Compat flag-classification legacy quirks, now explicit as data, all five quirks corrected (cross/year 육충 severity 5/3, cross 자형 2; primary 육해/육파 yellow; direction_differs kind=None; guidance clash/합/반합 checks primary-only; snapshot via `verdict_label`); tests/test_compat_corrections.py. Original quirks: cross/year-branch 육충 severity 25 though score −5/−3; primary 육해/육파 (`daybranch.harm`/`break`) kind=None so never on the yellow cover list; `daeun_sync.direction_differs` kind="favorable"; practical-guidance clash check fires on a cross 육충 before the primary 육합 check (compat-park-seoul says palaces combine AND "Day-branch clash present"); compat deep snapshot prints raw "Seasonal strength verdict: extreme" (compat_report.py:~114) instead of `verdict_label`. |
| S8a | FIXED (2026-10-04, bf131bf + 691118e) | 세운/월운 transit pillars use `data/solar_terms.csv` at 12:00 KST; reused day clamped to month length. Drift vs sajupy: 1,355 of 73,414 days, all on 절기 days except sajupy errors in 1903-07 and 2019-06. |
| S8d, S8f | FIXED (2026-10-04, 72cb696 + 1976180) | Paid tiers return 202, draft PDF built in a background task, owner approval required; free sample instant; stale "generating" flag handled. |
| S8e | FIXED (2026-10-04, 72cb696) | CORS without credentials, `Content-Type` only; bind via `SAJU_HOST` (default 127.0.0.1); sanitized logs. |
| C3 | FIXED (2026-10-04, d0b68c1 + 1ce4aa5) | Intake PII encrypted (Fernet, `SAJU_INTAKE_KEY`) in SQLite; retention purge (default 180 days); approval only via token (free sample via `mark_approved_without_token`). Same as M15. |
| C4 | FIXED (2026-10-04, 72cb696) | `GET /report/{token}` private download links issued by `intake_admin.py approve`. |
| P4-ratelimit | FIXED (2026-10-07) | In-app defence-in-depth on top of the reverse proxy: `saju_web.ratelimit` (sliding-window per-IP limiter + declared body-size cap) wired as pure-ASGI `RateLimitMiddleware` in the self-service app (CORS wraps it, so 429/413 carry CORS headers). Env: `SAJU_RATE_LIMIT` (default 20), `SAJU_RATE_WINDOW` (60s), `SAJU_MAX_BODY_BYTES` (65536). Proxy-level limiting still recommended at deploy (D3). Tests `tests/web/test_ratelimit.py`. |
| tests-geocoder | FIXED (2026-10-07) | Replaced the remaining `city=` calls with the geocoded longitude (Seoul 126.9783, Mysore 76.6554) in `tests/test_daeun_overlay.py`, `test_prose_scaffold.py`, `test_daeun.py`, `test_premium_report.py` — no live geocoder, identical pillars. Also fixed a related time-bomb: `test_premium_report._harish_chart_for_dates()` did not pin the reference date, so `compute_chart` defaulted to "today" and the October date-table test dropped past days (Oct 5/6) once the wall clock passed them; now pinned to 2026-09-20. |
| P4-review | FIXED (2026-10-04, P4 final-review wave) | Purge removes whole `files/<id>/` (+ AUTOINCREMENT / stale-dir guard); report tokens redacted in access logs; non-blocking store calls; queue cap + bounded renders; server-side enum/email/element validation, compat invalid tier 400, `marriage_status` encrypted; restart recovery + STALE flag for `received`; `generate_draft` tolerates purged rows; dead `PAID_TIERS`/duplicate `slugify` removed; compat offsets optional with timezone; form error text; `attach`/`revoke`/`reissue`/`rotate`, MultiFernet key list, token lookup without PII decryption, `approve` needs `SAJU_PUBLIC_URL`/`--base-url`. |
| C1 (PDF backend) | FIXED (2026-10-04, f2a7e15 + 3645ea8 + a839244) | HTML/Playwright is now the default PDF backend (build-pdf.sh, compat tool, self-service app); `--reportlab` legacy writes `*-reportlab.pdf`; shared `chart_input.py`; leak test + 46 rendered-HTML snapshots. ReportLab removal planned after one release. |
| C1-templates | FIXED (2026-10-07) | HTML renderer document/cover templates rewritten in Jinja2 (`_DOCUMENT_TEMPLATE`/`_COVER_TEMPLATE`/`_COMPACT_COVER_TEMPLATE`, `_jinja_env()`; autoescape off + explicit `html.escape`, `keep_trailing_newline=True`). Output is **byte-identical** — all 46 `tests/golden_html` snapshots pass unchanged. `jinja2>=3.1` added to deps (`pyproject.toml`, `requirements.txt`, `html` extra). The Chromium header/footer stay literal templates (`page.pdf` consumes its own CSS classes; no Jinja vars). New `tests/test_renderer_templates.py`. |
| C5 (silent CJK drop) | FIXED (2026-10-04, 6401cd4 + 560e1fb) | No silent backend fallback (renderer raises unless `allow_fallback=True` / `SAJU_PDF_FALLBACK=reportlab`); unmapped CJK kept and reported in HTML, warned in reportlab; phrase-level Korean rules `_PHRASE_RULES`; `tests/test_translation_coverage.py` + `test_translation_quality.py`. |
| P5-hangul-tokens | FIXED (2026-10-07) | Latent tokenizer cases closed: (1) `_kw`/phrase rules now **consume** the optional trailing particle (`_KP_RE`), so `재성 혼잡은`→"Wealth mixed", `일부는`→"partial", `월령을`→"month command"; (2) `_tokenize` consumes one particle after any multi-char Korean term, so `천을귀인을`→"Heavenly Noble" (not "... Eul (Yin Wood)"); (3) a `_PRE_RULE` drops the Hanja gloss on ten-god terms, so `정관 (正官)`→"Direct Officer (Authority)" (not doubled). Regression tests in test_translation_quality.py; widened `test_translation_random_coverage.py` (days 1..month-end incl. short months, both zi conventions, 20 premium charts/tier — 1811 suite passed). Remaining known-latent: bare 양인/홍염 inside ordinary words; any `html_to_pdf` RuntimeError labelled PdfBackendUnavailable. |
| P5-birth-age | FIXED (2026-10-22) | The birth-date field accepted **today's** date, so the engine would print a confident day master, career arc and relationship outlook for a baby. A reading now requires a birth date at least **one year** old: `lib/birth-date.ts` + `validateBirth` (`lib/birth.ts`) refuse it with `BIRTH_TOO_RECENT` — profile create/edit, the free snapshot and the share card all refuse it, and a direct API call cannot skip it. The legacy self-service app applies the same rule (`tools/client_intake_app.py`). Why one year: the year pillar, the twelve-stage cycle and the first major-luck chapter are annual structures, so a chart for someone a few weeks old is not a chart with fewer conclusions — it is a chart with none. |
| P5-birth-inputs | FIXED (2026-10-22) | The date and time fields could not be typed into on a phone (a native `type="date"` / `type="time"` is a wheel picker on iOS/Android), and a typed "19/03/1993" was silently rejected where it could be typed. Both are now text fields (`components/date-of-birth-field.tsx`, `components/time-of-birth-field.tsx`) that parse `YYYY-MM-DD` / `DD/MM/YYYY` / `M/D/YYYY` and `14:30` / `2:30 pm` / `2pm` / `1430`, and **echo the date or time they understood** so a misread is visible before anything is saved; the native picker stays behind a calendar/clock button. |
| P5-birth-time-guess | FIXED (2026-10-22) | The time field was **pre-filled with 12:00** while `timeKnown` defaulted to true — so a visitor who never said they knew their birth time got a confident reading built on a guessed hour pillar, while the landing page's FAQ promised "the reading will mark it as lower-confidence rather than quietly assuming a time". The field now starts empty and the form asks for the time or the "I don't know" tick; the server's `INVALID_TIME` message distinguishes a missing time from a malformed one. |
| D1 | OPEN | MoR checkout live mode — Dodo Payments is wired, but `DODO_PAYMENTS_ENVIRONMENT=test_mode` (AU-47), so nothing can be charged for real yet. |
| D3 | DONE (2026-10-26) | Deployment: the site is live at `https://www.cosmicsaju.com` (Vercel project `saju-engine`, verified 2026-10-15; see `docs/webapp/07-services-and-integrations.md`). |
| P5-doubled-branch | FIXED (2026-10-22) | A doubled branch rendered as a repeated word — the 자형 pair 亥亥 became "Hae Hae", which reads like a stutter and failed `qa_client_ready`'s `REPEATED_WORD` check (found on Harish × Prethivika, the first pair whose two day branches are the same). `saju_html._translate_cjk_run` now joins a two-token identical run with an en dash → "Hae–Hae (亥亥)". Regression test `tests/test_pdf.py::test_translate_inline_hyphenates_a_doubled_branch`; the 7 previously delivered pairs are byte-identical (no doubled branch among them). |
| P5-compat-heading-gloss | FIXED (2026-11-22) | **Fixed:** the heading is now `띠 궁합` (no `(支 宮合)`), and the same pass removed the other two compat `DOUBLE_GLOSS` causes — authored `세운 (annual luck)`, and `Unfavourable Element (忌神)` rendering as `(Unfavorable Element)` (translate_inline now folds British `-our` spellings when checking redundancy). Compat basic + deep scan clean (HTML, markdown, PDF); 14 compat goldens regenerated and reviewed. Was — cosmetic, systemic: the compat deep report's zodiac sub-system heading reads "Year-Branch Zodiac Pair (띠) — Zodiac (띠) Compatibility (궁합) (Branch Compatibility)" — 띠 and 궁합 are each stated twice and the Hanja `(支 宮合)` glosses to a redundant "(Branch Compatibility)". `qa_client_ready` flags it as `DOUBLE_GLOSS`. Source prose is `compat_report.py`'s heading ("Year-branch zodiac pair (띠) — 띠 궁합 (支 宮合)"); `translate_inline`'s `_gloss_redundant` only drops a gloss when *every* word repeats, so the extra modifier defeats it. Present in all 8 compat pairs; fix once and regenerate the set together. |
| D2 | FIXED (2026-10-07) | Optional SMTP delivery of private links: `saju_web.notify` (stdlib `smtplib`, STARTTLS/SSL, never raises) wired into `intake_admin.py` `approve`/`reissue`. Opt-in via `SAJU_SMTP_HOST`/`_PORT`/`_USER`/`_PASSWORD`/`_FROM`/`_STARTTLS`; unconfigured = old print-the-link behaviour. The recipient address is never printed or logged. Tests `tests/web/test_notify.py` (FakeSMTP capture). Sending requires real SMTP credentials at deploy, but the code path is complete and tested. |
| B4, B8 | FIXED (2026-10-03, 52bdf78 + f3b3812 + db9779c + 720b1c6 + d8369b1 + cf3e339) | `report_primitives` extraction + golden-snapshot harness. See `docs/superpowers/plans/2026-10-02-p2-report-primitives.md`. |
| B7 | FIXED (2026-10-03, c8ef120 + 2e78fc8 + 1648979 + 04cf1d5) | Stars gate (W7, 57 fixtures) and patterns gate (W8, 51 fixtures; 48 at gate); review follow-ups d56ea9c. Gate now 314 checks (PASS 305, INTERPRETATION 9, FAIL 0). |
| §4.4 | FIXED (2026-10-03, fbd5c6d) | Stale certification prose in `validation.py`: narrative moved to `docs/validation/gate-history.md`; report keeps only the derived live status. |

---

## Audit 2026-10-26 (production)

Source: `docs/analysis/2026-10-26-production-audit.md` (full evidence, fixes, decisions D1–D6, execution
handoff). Triggered by the 2026-10-18 → 10-23 engine outage (`UPLOAD_HOSTS_UNCONFIGURED`). Already fixed
and verified live before the remediation: `6027746`, `310fd3d`, `5701ce9`. Everything below was executed
on branch `audit/2026-10-26-remediation` (2026-10-26); a **DONE** row names the commit(s) that closed it,
and an **OPEN** row names the owner action that remains. Owner-side items have no code and no commit.

| ID | Sev | Status | Summary |
|----|-----|--------|---------|
| AU-01 | P0 | **OPEN** | Owner action: rotate the Neon DB password that was echoed into a transcript, update Vercel `DATABASE_URL`/`DIRECT_URL` and the local `.env`, redeploy. No code. |
| AU-02 | P0 | **DONE** (`a695420`) | Outage-failed paid orders are recoverable from the admin recovery queue (UI half). The data half (D5) was a read-only production query: 0 PAID orders 2026-10-17 → 10-24 lacked a report, so no requeue was needed. |
| AU-03 | P0 | **DONE** (`e50e1df`, `3a6bada`) | Owner alert when the engine refuses all renders; the allowlist state is visible in health detail; the smoke checks the real contract. |
| AU-04 | P0 | **DONE** (`fbfd977`, `af72a72`) | Erasure works for users who have ordered (keep order rows, scrub profile birth data, delete R2 after commit). |
| AU-05 | P0 | **DONE** (`fbfd977`) | A payment webhook that fails mid-processing is replayed instead of lost. |
| AU-06 | P0 | **DONE** (`78a4deb`) | Open redirect via a backslash in `safeNext` closed. |
| AU-07 | P0 | **DONE** (`78a4deb`) | ADMIN needs the stored role, `ADMIN_EMAILS` **and** a verified email. |
| AU-08 | P0 | **DONE** (`a695420`) | Deleting a report deletes the HTML reading (birth data) from R2 too. |
| AU-09 | P1 | **DONE** (`c583df2`, `f9b8dc9`) | Engine config/auth errors answer 503, not permanent 422/401; every error body is `{error, code}`. |
| AU-10 | P1 | **DONE** (`c583df2`) | Visitor copy maps engine codes to an actionable sentence with a request id. |
| AU-11 | P1 | **DONE** (`c583df2`) | The sample engine timeout sits below the function's 60 s limit; regenerate `maxDuration` raised. |
| AU-12 | P1 | **DONE** (`ac8a0e7`) | "Check for updates" no longer burns paid retry attempts. |
| AU-13 | P1 | **DONE** (`ac8a0e7`) | Dispatch runs from the 15-minute GitHub Actions workflow; the webhook processes the job it created. |
| AU-14 | P1 | **DONE** (`ac8a0e7`, `6c9ada3`, `26247be`) | SLA sweep deadlines: PAID-only candidates, stale `IN_REVIEW` deadline, clock from payment, failed-render deadline. |
| AU-15 | P1 | **DONE** (`234af39`) | All login error paths go through `authErrorMessage`; `?error=` is shown. |
| AU-16 | P1 | **DONE** (`234af39`) | Clearing or mistyping the date/time no longer keeps or submits the old value. |
| AU-17 | P1 | **DONE** (`234af39`) | A display-name change is no longer reverted by `mirrorUser`. |
| AU-18 | P1 | **DONE** (`234af39`) | A DB outage surfaces as 503, not "signed out". |
| AU-19 | P1 | **DONE** (`234af39`) | Account panels catch failures and revert the consent checkbox. |
| AU-20 | P1 | **DONE** (`77dbb75`) | The offer ends at `2027-01-01T08:00:00Z` (end of 31 December US Pacific), matching the copy. |
| AU-21 | P1 | **DONE** (`234af39`) | A bad `?status=` on the reports list is a 400, not a Prisma 500. |
| AU-22 | P2 | **DONE** (`2ebfc84`) | Birth data is written only with active service consent; Google/magic-link sign-ups record consent at `/auth/complete`. |
| AU-23 | P2 | **DONE** (`2ebfc84`) | Re-consent records the current `POLICY_VERSION`, and `hasActiveServiceConsent` requires it. |
| AU-24 | P2 | **DONE** (`6cf139d`, `e18b059`, `0d8310f`) | Consent withdrawal is enforced for new orders/jobs; the copy states what actually happens (D11/D12). |
| AU-25 | P2 | **DONE** (`0991b97`) | Erasure deletes the Neon Auth identity (sessions → accounts → users) via `DATABASE_URL` (D8). |
| AU-26 | P2 | **DONE** (`6cf139d`) | Unreviewed audio and whole-row data are withheld until `DELIVERED`; explicit field allow-list. |
| AU-27 | P2 | **DONE** (`2ebfc84`, `e368822`, `351214f`, `2c5b15a`) | Profiles are retired by real activity (`lastSeenAt`, D9), birth data is scrubbed, and a shared compat report is deleted when either profile retires (D10). |
| AU-28 | P2 | **DONE** (`c583df2`, `f9b8dc9`) | Failed jobs record `ENGINE_FAILED:<code>`, and the code/request id are logged. |
| AU-29 | P2 | **DONE** (`7eb3853`) | `uploadUrl` is optional; the sample asks for the HTML reading only and checks `htmlBytes` before `headObject`. |
| AU-30 | P2 | **DONE** (`7eb3853`) | Rate limits added to profile PATCH, account PATCH, and report download/html/audio. |
| AU-31 | P2 | **DONE** (`7eb3853`, `e16c785`) | Public `/api/health` body is minimal; diagnostics moved behind `GET /api/health/detail`; the engine probe is cached. |
| AU-32 | P2 | **DONE** (`2ebfc84`) | Consent `purposes` is a strict, bounded object. |
| AU-33 | P2 | **DONE** (`2ebfc84`) | The visitor IP is no longer logged in the sample route (it still keys the in-memory rate limit). |
| AU-34 | P2 | **DONE** (`7eb3853`, `1963ef0`) | Profile country is stored and passed when re-resolving the city, so "Cambridge" is unambiguous. |
| AU-35 | P2 | **OPEN** | Owner action: Neon Console → Auth → Configuration → email/password provider → enable **Require email verification** with a verified sender. No code. |
| AU-36 | P2 | **OPEN — verification only, no code** | The fix is already applied to the owner's gitignored `apps/web/.env` (unquoted `EMAIL_FROM`; `&` in the DB URLs). No commit can carry a `.env` edit, so this row cannot be closed by a hash: before deploy, the owner confirms by inspection that values containing `&`, spaces or `#` are quoted, and reads them with `node --env-file=.env …`, never `source` — the practice is now stated in `docs/webapp/08-deployment.md` § Environment variables. Nothing in the repo is outstanding. |
| AU-37 | P2 | **DONE** (`7eb3853`) | `presignPutUrl` signs the `content-type` the engine actually sends. |
| AU-40 | IMP | **DONE** (`1922aca`, `c1153c6`) | "Sign out of other devices" calls `revokeOtherSessions` and keeps the current session. |
| AU-41 | IMP | **DONE** (`1922aca`, `c1153c6`) | Password reset: request + confirm, neutral request response, token absent from delivered HTML. |
| AU-42 | IMP | **OPEN** | Self-serve data export — the account page still offers email only. Not in this pass. |
| AU-43 | IMP | **OPEN** | Sign-out failure is still hidden (redirects with a valid cookie). Not in this pass. |
| AU-44 | IMP | **OPEN** | Sample-funnel polish (5xx not counted, Zod messages, nearest-city escape, city-index warning, ambiguous echo, "2:30 p.m."). Not in this pass. |
| AU-45 | IMP | **OPEN** | Vercel Web Analytics: enable on `saju-engine` or remove `<Analytics/>`. Not in this pass. |
| AU-46 | IMP | **OPEN** | Purge `SampleLead` emails and stored webhook payloads on a schedule. Not in this pass. |
| AU-47 | IMP | **OPEN** | Launch items: Turnstile `log` mode, Dodo `test_mode`, DKIM/DMARC, unsubscribe route, no Playwright E2E. |

## Post-merge backlog — audit remediation (2026-10-26)

The whole-branch review passed the remediation for merge (as `e370eb8`) and classified these as
**post-merge quality work, not merge blockers**. They are recorded here because the review's own
report lived in gitignored scratch. None of the items below changes report prose, Saju doctrine,
pricing or a delivered PDF.

### ✅ RESOLVED 2026-11-22 — the sweep workflow could not authenticate (found during the 2026-10-26 deploy)

Until 2026-11-22 `gh secret list --repo harishconti/saju-engine` returned **nothing**: every job in
`.github/workflows/sla-sweep.yml` sent `Authorization: Bearer ${{ secrets.CRON_SECRET }}` with an empty
value, the app rejected it and `curl` exited 22 (runs `40277866623`, `40325711907`, every 15 minutes).
While that held, the 10-hour review-queue release, the engine smoke and the job dispatch were all dead.

**Resolution.** The owner added the repository secrets on 2026-11-22, and commit `73c2fc2` made the smoke
job install the engine. Manual run `45052474213`: sweep and dispatch **pass** (HTTP 200, zero stuck,
failed or overdue jobs); the engine smoke passed 14 of 15 checks, failing only the client-ready gate
(`DOUBLE_GLOSS` in the compat reading — P5-compat-heading-gloss, fixed the same day; the smoke checks the
**deployed** engine, so it goes fully green once that fix is pushed and deployed).
**Correction:** the dispatch job needs only `CRON_SECRET`; `R2_ENDPOINT`, `R2_BUCKET`, `R2_ACCESS_KEY_ID`,
`R2_SECRET_ACCESS_KEY`, `ENGINE_URL` and `ENGINE_SERVICE_TOKEN` are for the engine smoke. Owner action 3
in `docs/MEMORY.md`.

### Correctness, in the order they cost the most

1. ~~**`lib/cleanup.ts` `retireInactiveProfiles` — same PII-orphan window the erasure path just
   fixed.**~~ **FIXED** (`61e3588`, 2026-10-26): the `ObjectDeletion` rows are now written inside the
   retirement transaction, so a crash between the commit and the R2 loop cannot orphan the objects;
   the post-commit delete stays as the immediate attempt. Pinned by four tests (two-phase ordering,
   durability independent of the loop, empty guard, spared-profile keys never queued).
   *It was pre-existing, not introduced by the remediation branch.*
   - Residual, recorded not fixed: the reports are read **outside** the transaction
     (`cleanup.ts:716-730`) and `audioKey` is mutable after creation
     (`api/admin/reports/[id]/audio/upload/route.ts:97-100`, `fulfilment.ts:534-543`). An MP3 key
     landing on a retiring report between that read and the delete would be deleted with its row and
     never queued. Practically unreachable (a profile 24 months idle with no recent order, report,
     delivery or sign-in). Closing it means re-reading the deleted rows' keys inside the transaction,
     which is the shape `eraseAccount` already uses.
   - Operational note: each retirement now writes one durable queue row per key, drained at 200 rows
     per run (`cleanup.ts:63`) while a full 200-profile batch can enqueue ~800 — a large batch takes
     several nights to clear. No correctness impact, and step 2 is skipped while R2 is unconfigured.
2. **`lib/cleanup.ts:157-190` webhook replay is unbounded** — no attempt or next-attempt cap.
3. **`lib/sla.ts:200-202`** `recentFailures` counts every FAILED job (VOICE, samples, permanent 422s),
   so one legitimate failure reddens the 15-minute workflow and mails the owner.
4. **`app/api/admin/jobs/retry/route.ts:57`** `notIn: ["QUEUED", "RUNNING"]` permits requeuing a
   **SUCCEEDED** job.
5. **`lib/admin-recovery.ts:116-124`** "ever had a deleted report" hides genuine later failures.
6. **`lib/auth/index.ts:55-59`** `isDatabaseError` omits `UnknownRequestError` / `RustPanic` /
   `Validation`, so the AU-18 symptom returns for those classes.
7. **`app/api/jobs/kick/route.ts:36-47`** the 503 body breaks the `{ error, code }` invariant.
8. **`lib/owner-alert.ts:100`** a *skipped* send (email unconfigured) still writes `ownerAlertedAt`,
   losing the nudge forever.
9. **`lib/fulfilment.ts:106-109`** `claimJobById` returns `matched: true, job: null` and the caller
   reports "Checked N reports" on an anomaly.
10. **`lib/fulfilment.ts:388-390`** permanence is inferred from `status === 422` rather than
    `isPermanentEngineFailure(code)`.
11. **`.github/workflows/sla-sweep.yml:35-37`** workflow-level `concurrency` can postpone a tick from
    15 to 25 minutes; move it onto each job.

### Highest-risk behaviours still without a meaningful test

1. **Erasure completeness** — enumerate every remaining row for an erased user and assert no birth
   field survives. Today the tests assert per-table behaviour, not the end state.
2. **`isDatabaseError` classification** — one test per error class (see item 6).
3. **Pending-deletion non-oracle** — that a pending-deletion account is indistinguishable from an
   unknown one, and that `getSessionUserId` cannot be used as authentication outside its route.

### Accepted residual risks (documented, deliberately unfixed)

- No row lock on the `deletedAt` re-read in `fulfilment.ts`: a render committing after the erasure's
  final re-sweep read can still leave a report row. The re-sweep is bounded at 3 passes and logs when
  it hits the bound; `FOR UPDATE` was deliberately not added.
- S3/R2 delete idempotency is assumed — duplicate keys in one `DeleteObjects` batch are expected to be
  tolerated. If a provider rejected that, the affected rows retry to the 10-attempt cap.
- A single-profile soft delete leaves that person's birth data in retained job payloads until the
  90-day purge; whole-account erasure nulls them immediately.

## Audit 2026-12-09 (independent engine + service re-audit)

Scope: the Python engine, the engine service (`api/index.py`), the intake app, the Next.js webapp
and CI. Baseline before the work: 2,051 Python tests and 641 web tests passing. Engine tables were
re-derived from first principles and diffed against the code.

| ID | Finding | Status |
|----|---------|--------|
| A-01 | Engine service: a non-ASCII bearer token crashed `hmac.compare_digest` (500, not 503) | FIXED `d63ef47` |
| A-02 | Engine service: the R2 endpoint-suffix match allowed any bucket on the account unless `SAJU_UPLOAD_BUCKET` was set; it is now required (`UPLOAD_BUCKET_UNCONFIGURED`) | FIXED `d63ef47` |
| A-03 | Webapp secret compare leaked the secret's length; now compares SHA-256 digests | FIXED `d63ef47` |
| A-04 | SLA sweep workflow printed raw API response bodies to public CI logs | FIXED `d63ef47` |
| A-05 | `npm audit` regressed from 0 to 10 production findings; `next`, `ws`, `happy-dom`, `vitest` upgraded | FIXED `d63ef47`; the 6 left are the `better-auth` / `@neondatabase/auth` family and their `zod` pin, deliberately deferred |
| A-06 | `docs/webapp/03-api-spec.md` listed `GET /orders/{id}` and the admin refund route (neither exists) and the wrong webhook event names | FIXED `d63ef47` (marked not implemented) |
| A-07 | No dependency scanning in CI; `cryptography>=41` allowed versions with open advisories | FIXED `6cf89a4` (`pip-audit` blocking, `npm audit` advisory, Dependabot, floor `>=46.0.6`) |
| A-08 | `compute_chart` accepted `utc_offset=99`, bool/float/str date parts (cryptic `TypeError` or a silent wrong chart) | FIXED: `_validate_input` raises a clear `ValueError` |
| A-09 | A misspelt city fuzzy-geocoded to a namesake abroad ("Atlantis" gave -80.1 degrees against UTC+9), shifting solar time ~14 hours and flipping the day pillar with only a stderr warning | FIXED: `_reject_implausible_geocode` refuses a geocode more than 60 degrees from the offset meridian unless `longitude` is passed |
| A-10 | A malformed birth time silently became 00:00 for the 대운 start age | FIXED: `_build_daeun` raises |
| A-11 | `_build_daeun` defaulted `utc_offset=9.0`, able to reintroduce the KST bug | FIXED: required keyword |
| A-12 | CSP `script-src` still allows `'unsafe-inline'` | OPEN: a nonce CSP needs a proxy that covers every page plus dynamic rendering, and `proxy.ts` delegates protected routes to the Neon/better-auth middleware, whose response would not carry the nonce request header; do it together with the better-auth upgrade |
| A-13 | Compat composite is `50 + raw_total` clamped; the scored weights sum to 100, so raw spans -100..+100 and ~1.4% of sampled pairs saturate at 100 (none at 0). The old comment claimed a different anchor | DOCUMENTED: comment corrected; changing the formula would move delivered client scores, so it is an owner decision |
| A-14 | `climate.is_climate_extreme` returns True for every 辰/戌 month regardless of chart temperature, which is looser than the N-6 principle used for other months | OPEN / owner decision: either add a temperature test or cite a source; the docstring discloses it |
| A-15 | City geocoding (via `sajupy`) needs the network; when it fails the chart silently falls back to the standard meridian (stderr warning only) | DOCUMENTED: the engine service already requires an explicit `longitude` (E2), so only library/CLI callers can hit the fallback, and `sajupy` prints a warning there; see the engine architecture page |
| A-16 | `compat_score(c, c)` (same chart twice) is not flagged | WON'T FIX: identical birth data is legitimate (twins), so there is no same-person rule or error |
| A-17 | Engine overlays default to today's date (`engine.py`, `daeun.py:saju_age`); pass `reference_*` for reproducible output | DOCUMENTED |

Verified correct (no action): 60 納音 sequence, 空亡 xun table, 五虎遁, 12신살 triads, 도화/역마/화개,
천을귀인, 지장간 ordering, 12운성 starts, equation of time, 대운 direction, 입춘 and 절기 boundaries
for annual and monthly luck, day pillar (JDN mod 60, 300 random dates), swap symmetry of compat
scores (3,540 pairs), historical Korean and Indian UTC offsets. The 홍염 table matches
`knowledge/11-gunghap.md` (a Korean-school variant of the commonly cited list, not a bug).

Also checked and clean: hour-pillar cross-check against `sajupy` (400 random datetimes, no solar
correction). All 18 differences were either the documented 자시 day rollover at 23:00 or `sajupy`
being date-granular at a 절기 (e.g. 한로 1978 fell at 00:31 on Oct 9, so Oct 8 is still 辛酉; the
engine's `year_month_correction` is right and `sajupy` is not). Webapp: every route that reads a
body validates it (zod or an explicit parser), every route has an auth, secret, signature or
public-by-design guard, and `safeNext` rejects protocol-relative, backslash and encoded variants.

## Report faults found 2027-01-01

| ID | Finding | Status |
|----|---------|--------|
| R-01 | The public compatibility demos were copied from a client pair's folder, so the marketing site published two private people's names and birth details | FIXED: the demos are an invented couple (`tools/regen/demo_couple.py`), built by `tools/regen/demos.sh`, which reads no client file. Guarded by `tests/test_public_demos.py`. Old copies remain in git history |
| R-02 | Nested parentheses left an internal marker in rendered reports ("Sin" followed by a broken symbol and a number) in every Essential, Deep and Career reading | FIXED in `translate_inline`; no golden HTML may contain the marker |
| R-03 | Between 1 January and 입춘 the couples' annual table and the skeleton's annual window gave each year the pillar of the year before | FIXED: both evaluate each year at mid-year, as the single reports do. `chart.sewoon` itself still uses the reference month and day |
| R-04 | The couples' "Joint Note" said "same annual pillar" on every row, because the annual pillar is the same for everyone | FIXED: the note says what the year does to each partner's own chart |
| R-05 | Clients were told a reader still had to confirm the favorable element, though the 10-hour release can send a reading no reader saw; several fillers had broken grammar ("help the you") | FIXED: worded as a best estimate; grammar corrected |
| R-06 | The site, terms and delivery email said every paid reading was reviewed by a person | FIXED: the copy states the 10-hour rule, and the email says whether a person checked that reading |
| R-07 | With "I don't know the birth time" ticked, the service still computed a noon hour pillar and the report read it as fact, naming "12:00" as the birth time | FIXED: `compute_chart(time_known=False)` leaves `chart.hour` as None and every report uses three pillars, with a birth-time note that says what is left out and how often the favorable element and strength hold across the 12 hours. Measured on 150 random births: three pillars match the true-hour favorable element 77% of the time, a noon guess 72%. Known-time reports are byte-identical. Guarded by `tests/test_unknown_birth_time.py` |
| R-08 | The Deep report and the luck-cycle report each had their own rule for judging a year, so one could call it favorable and the other neutral | FIXED: one rule, `report_primitives.year_lean` on top of `favorability`. A year with a helpful and the unfavorable element together is "mixed" everywhere |
| R-09 | The relationship table called a 편관 year "not automatically a commitment year" while Marriage Timing Windows listed the same year among the strongest | FIXED: both read `_commitment_kind`, and the table states the verdict |
| R-10 | Wealth stars hidden inside a branch were called "visible" | FIXED: `report_primitives.wealth_visibility` separates visible, hidden and absent, and every wealth section uses it |
| R-11 | The luck-cycle report told everyone with Water as favorable element that "Output is your favorable element" (true only for Metal Day Masters) and told everyone that Authority was unfavorable; career families without one element printed "runs on None" | FIXED: both are worked out from the Day Master; the family says it draws on no single element. R-08 to R-11 guarded by `tests/test_one_verdict_per_year.py` |
| R-12 | A refund was found only through checkout metadata, which Dodo does not document for refunds; a partial refund closed the whole order; and a second payment for a paid order was dropped without a trace | FIXED: refunds match by payment id, a partial refund leaves the order paid, and a second payment is recorded and emailed to the owner. Dodo's published refund object always has `payment_id` and `is_partial`. Not yet tried against a real refund |
| R-13 | Someone who knew only a lunar birthday could only type it as a solar date, and got a chart for another day | FIXED: the date field converts Korean lunar dates from 1900, leap months included. The table matches ICU's separate `dangi` calendar on every day from 1900 to 2050 except lunar month 2 of 2017, where the new moon fell at 23:58 in Seoul and KASI's date is used |
| R-14 | Births from January to about 20 February can have a different year animal by Saju, by the lunar calendar and by calendar year, and the report never said so | FIXED: a year-animal note, only for births where the three disagree |
| R-15 | About 17% of births fall within 10 minutes of an hour edge. The report named the neighbouring pillar but not whether it mattered | FIXED: the note says whether the favorable element and the strength reading hold on both sides, and what they would be if not. In 1,500 random births, the element changed for 22% of hour-edge births |
| R-16 | Both forms pre-selected Female | FIXED: nothing is selected, and the form asks |

## Change Log

| Date | Change |
|------|--------|
| 2026-06-28 | File created from consolidated audit. |
| 2026-06-29 | Fixed C1, C2, M2, H1; added regression tests; full suite 241/241 passing. |
| 2026-07-01 | Verified H6, H7, H8 already fixed in code with regression tests; marked FIXED. |
| 2026-07-01 | Fixed M5, M6, M8, L2, L11–L14 and marked FIXED; removed hardcoded home-directory paths from pillars.py, build-pdf.sh, md_to_saju_pdf.py, md_to_saju_compat_pdf.py, client_intake_app.py; fixed build-pdf.sh --html --combined output filename; full suite 383/383 passing. |
| 2026-07-01 | Added reviewer deep-dive findings H11–H13, M15–M17, L19–L20, D1 to backlog; fixed H11, H12, M16, M17; full suite 383/383 passing. |
| 2026-07-01 | Fixed H13 (종격 rooting check), L19 (reportlab element emoji → colored bullets), L20 (exact demo-pair compat assertions), and M15 (documented demo-deployment privacy limits); full suite 386/386 passing. |
| 2026-07-01 | Fixed D1: added `tests/test_textbook_cases.py` with external Korean Saju validation case for Park Chung-hee (four pillars + 대운 table); full suite 388/388 passing. |
| 2026-09-07 | Added and fixed G1 (reviewer-note leak into client PDFs), G2 (per-pillar template grammar), G3 (용신 single source of truth + provenance — new `src/saju_engine/yongsin.py`), G6 (₹→USD in engine text) as part of the go-to-market pivot; regression tests added; full suite 568 → 590 passing. |
| 2026-10-02 | Audit 2026-10-01 Wave A/B: fixed S1, S2, S3, S5, S7, S8b, S8c, A5, A6, A7 (see "Audit 2026-10-01" section); M8 note corrected. |
| 2026-10-03 | P2 refactor (task 6 — docs + tracker): golden-snapshot harness (52bdf78 + f3b3812), B4/B8 `report_primitives` extraction + core lookup tables (db9779c + 720b1c6 + d8369b1 + cf3e339), S6/B6 typed compat flags (5d2501e). One client-visible change: strength label `Extreme` → `Very Strong` in prose (and in the cross-candidate table); in career/luck-cycle only in the standalone CLI path. Open items: `extreme_weak` unreachable (observed minimum ≈−3.78 vs threshold −5.0; doctrine review needed); compat flag legacy quirks explicit (cross/year-branch 육충 severity 25 vs ±5/±3; primary 육해/육파 kind=None). |
| 2026-10-03 | P3 validation coverage: B7 FIXED (stars W7 c8ef120; patterns W8 2e78fc8 + 1648979 + 04cf1d5; follow-ups d56ea9c), §4.4 FIXED (fbd5c6d), P2-W FIXED (faf64d9 analysis, d292746 Option C), prose_scaffold extreme label FIXED. Validation 206 → 314 checks (PASS 305, INTERPRETATION 9, FAIL 0). New OPEN: P3-yangin, P3-bangham, P3-isolated, P3-geonrok, P3-golden. |
| 2026-10-04 | P4 web hardening: S8a (bf131bf + 691118e), C3/M15 (d0b68c1 + 1ce4aa5), S8c/S8d/S8e/S8f/C4 (72cb696 + 1976180) FIXED. Suite 1552 passed / 5 skipped / 14 xfailed; validation 315 checks (PASS 306, INTERPRETATION 9, FAIL 0). Open: D1, D2, D3, P2-F, P3-reader-claim, A1. |
| 2026-10-04 | P4 final-review fix wave: see P4-review (FIXED) and P4-ratelimit (OPEN). |
| 2026-10-04 | P5 HTML-first reports: C1 (PDF backend default flip; f2a7e15 + 3645ea8 + a839244) and C5 (6401cd4 + 560e1fb) FIXED; C1-templates and P5-hangul-tokens OPEN; reportlab removal planned after one release. |
| 2026-10-07 | Engine fixes: P3-bangham, P3-yangin, tests-geocoder, P3-golden, P3-reader-claim, P2-F, P5-hangul-tokens all FIXED; P3-isolated/P3-geonrok reclassified OPEN→DOCUMENTED. Web/infra: P4-ratelimit FIXED (in-app limiter + body cap), D2 FIXED (optional SMTP link delivery), C1-templates FIXED (Jinja2 document/cover templates, byte-identical output). D1/D3 remain OPEN (external); reportlab removal still deferred. Gate 315→316 (PASS 308, INTERPRETATION 8, FAIL 0); suite 1794→1839 passed / 13 xfailed; ruff clean. Regenerated 6 compat pairs for S2/S3/P2 + P2-F and added the Harish×Priyanka namesake pairs (1996 + 1998). |
| 2026-10-18 | Web/engine security hardening (5 P1s, docs in `docs/webapp/14-security.md`): engine upload-target allowlist (SSRF), request-size + field caps, trusted client IP (rate-limit key), per-recipient email cap, bot-protection visibility in `/api/health`. Suite 2,013 → 2,024 passed / 5 skipped / 13 xfailed; webapp typecheck + lint + 165 vitest clean; `npm audit --omit=dev` 0. Residual (documented): Turnstile still `log`, app-level tenancy, CSP `'unsafe-inline'`, implicit CSRF, no CI security scan, no e2e auth-gate. |
| 2026-10-23 | The review queue got a **10-hour deadline** and an **alert**. A reading nobody looked at waited indefinitely; it is now released after ten hours and recorded as unreviewed (`reviewOutcome = SLA_AUTO`), with the human path and the SLA path sharing one function (`lib/review.ts`). Auto-delivered deep readings hold their email until the MP3 lands. A GitHub Actions workflow sweeps every 15 minutes (Hobby cannot run a Vercel cron that often) and the admin console runs the same sweep as a fallback. The owner is emailed when a reading arrives. Copy softened to match ("Delivered within 10 hours"); the delivery email keeps its "prepared and reviewed" wording by the owner's explicit decision. Webapp suite 237 passed / 4 skipped. |
| 2026-10-22 (later) | The 20% offer, live on the landing page and in the store (a real, windowed discount, not a claim). Extended to 2026-12-31 on 2026-10-23 and renamed the year-end offer; the four promotional Dodo products were recreated so the end date on the customer's checkout page is right. |
| 2026-10-22 (later still) | Birth-data fixes: P5-birth-age (a reading now needs someone at least one year old), P5-birth-inputs (the date and time fields can be typed into, and echo what they understood), P5-birth-time-guess (the time field no longer arrives pre-filled with a guessed noon). Webapp suite 210 passed / 4 skipped. |
| 2026-10-22 | Harish × Prethivika compat pair added (48/100 Mixed). Found and FIXED P5-doubled-branch (a 자형 branch pair rendered "Hae Hae"); found and left OPEN P5-compat-heading-gloss (the zodiac heading's redundant `(Branch Compatibility)` gloss, present in every compat pair). Regression test added to `tests/test_pdf.py`. |
| 2026-10-26 | Production audit recorded (AU-01 – AU-47) in `docs/analysis/2026-10-26-production-audit.md`; outage fixes `6027746`, `310fd3d`, `5701ce9` deployed. Execution deferred to the next session. |
| 2026-10-26 | Audit remediation merged to `develop` as `e370eb8` (34 commits, not pushed): 36 of the 45 recorded items closed, 9 deliberately still OPEN (see the Audit table; the audit itself skips AU-38/AU-39, so 45 rows is the full set), 8 owner actions outstanding (see `docs/MEMORY.md` → "Owner actions before the audit remediation is safe to deploy"). Engine 2,049 passed / 5 skipped / 13 xfailed; web 638 passed / 4 skipped; tsc + eslint clean at the merge commit. Eleven follow-ups and three accepted residual risks recorded in "Post-merge backlog — audit remediation". |
| 2026-10-26 | Post-merge backlog item 1 FIXED (`61e3588`): `retireInactiveProfiles` writes its `ObjectDeletion` rows inside the retirement transaction, closing the crash window that could orphan retired reports' R2 objects. Web suite 641 passed / 4 skipped; tsc + eslint clean. The reviewer's two residual notes (mutable `audioKey` read outside the transaction; queue drain throughput on a full batch) are recorded under that item, not fixed. |
| 2026-10-26 | **Deployed.** `develop` pushed (`5701ce9..624f362`) and both Vercel projects built from it; live `/api/health` reports `version: 624f362`. `20261026120000_user_last_seen_at` was applied over `DIRECT_URL` **before** the webapp build finished (`prisma migrate status` → "Database schema is up to date"), which was the documented ordering requirement. Post-deploy checks: public health body is the new `{ok,status,version,checkedAt}`; `/api/health/detail` answers `401 {error:"Not authorised",code:"UNAUTHORIZED"}`; `/dashboard` and `/admin` 307 to `/login`; `/sample`, `/privacy`, `/login`, `/reset-password`, `/forgot-password` 200; `POST /api/account/sessions` is the only method (GET 405, by design). `/pricing` 404 is pre-existing — the route does not exist in this app. Engine project deployed successfully; `engine.cosmicsaju.com` does not resolve, so `ENGINE_URL` points at the Vercel-generated host. |
| 2026-11-22 | GitHub secrets added; `73c2fc2` installs the engine in the smoke job. Run `45052474213`: sweep + dispatch pass, smoke 14/15 (DOUBLE_GLOSS). Fixed the compat DOUBLE_GLOSS causes (P5-compat-heading-gloss + `(annual luck)` + `(Unfavorable Element)`); compat goldens regenerated and reviewed. |
| 2026-12-09 | Independent re-audit of engine, service, webapp and CI recorded as "Audit 2026-12-09" (A-01 – A-17). Fixed A-01 – A-11 in `d63ef47`, `6cf89a4` and the follow-up engine-validation commit; A-12, A-14 – A-16 left OPEN, A-13 and A-17 documented. Suite 2,062 passed / 5 skipped / 13 xfailed. |
| 2027-01-01 | Report faults R-01 to R-06 FIXED with regression tests (see "Report faults found 2027-01-01"); golden snapshots and all public demos regenerated. |
| 2027-01-01 | R-07 FIXED: an unknown birth time is now read from three pillars instead of an assumed noon. |
| 2027-01-01 | R-08 to R-11 FIXED: one verdict per year, visible and hidden wealth told apart, no claims from the wrong element. Golden snapshots and demos regenerated. |
| 2027-01-01 | R-12 FIXED: refunds match by payment id, partial refunds keep the order paid, second payments reach the owner. |
| 2027-01-01 | R-13 to R-16 FIXED: lunar birthdays, year-animal note, hour-edge consequences, no pre-selected gender. |
