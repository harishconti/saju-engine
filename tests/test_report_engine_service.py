#!/usr/bin/env python3
"""Contract tests for the report-engine service (`api/index.py`).

These call the endpoint functions **directly** rather than through `TestClient`.
That is deliberate, for two reasons:

  * The endpoints are plain synchronous functions, so the ASGI layer adds nothing
    except a dependency on starlette/httpx staying version-compatible (the local
    environment has httpx 0.28, whose `Client` no longer accepts `app=`, which
    breaks starlette 0.36's `TestClient`). Testing the logic directly is
    version-proof.
  * Auth failures raise `HTTPException` (which the ASGI layer would turn into a
    response) while validation failures return a `JSONResponse` with the error
    envelope. Asserting on both shapes explicitly documents which is which.

No network and no storage are used. The expensive end-to-end proof — a real
presigned PUT into R2, then download and sha256 compare — is done out of band;
see docs/webapp/05-report-pipeline.md §2.

Why these assertions matter: this service is the boundary between the webapp and
the engine, and its failure modes are quiet. A wrong pillar does not raise; it just
produces a wrong reading. So the chart assertions are on *known-correct facts* taken
from `candidates_horoscope/reports/rm/`, not on shape alone.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

import pytest
from fastapi import HTTPException

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from api.index import (  # noqa: E402
    CONTRACT_VERSION,
    ChartRequest,
    GenerateRequest,
    ScriptRequest,
    _http_error_handler,
    _status_for_code,
    _unexpected_error_handler,
    _validate_upload_url,
    _validation_error_handler,
    chart,
    generate,
    health,
    script,
)

TOKEN = "test-token"
AUTH = f"Bearer {TOKEN}"

RM = {
    "fullName": "Kim Nam-joon",
    "gender": "M",
    "birthDate": "1994-09-12",
    "birthTime": "13:28",
    "timeKnown": True,
    "timezone": "Asia/Seoul",
    "utcOffset": 9,
    "city": "Seoul",
    "latitude": 37.5665,
    "longitude": 126.978,
}


@pytest.fixture(autouse=True)
def _token(monkeypatch):
    monkeypatch.setenv("ENGINE_SERVICE_TOKEN", TOKEN)
    # The upload allowlist fails closed. Give the suite a small, explicit one; tests that
    # exercise the missing-allowlist path delete it themselves.
    monkeypatch.setenv("SAJU_UPLOAD_HOSTS", "pdf.test,md.test,html.test,127.0.0.1")
    monkeypatch.delenv("R2_ENDPOINT", raising=False)
    monkeypatch.delenv("SAJU_UPLOAD_BUCKET", raising=False)


def body_of(response) -> dict:
    """The JSON payload of a JSONResponse."""
    return json.loads(response.body)


def chart_request(**overrides) -> ChartRequest:
    return ChartRequest(**{**RM, **overrides})


# ─────────────────────────────── auth ───────────────────────────────


def test_health_requires_a_token():
    """AU-09 (2026-10-26 audit): a token mismatch is an engine-side fault, not a bad request.

    It used to be a 401, which `callEngine` folded into a 4xx "the engine rejected this chart" —
    the same permanent bucket as malformed birth data. A wrong shared secret is a deployment
    problem, so it is a 503 and carries a code the webapp can map.
    """
    with pytest.raises(HTTPException) as exc:
        health(authorization=None)
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "ENGINE_UNAUTHORIZED"

    with pytest.raises(HTTPException) as exc:
        health(authorization="Bearer wrong")
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "ENGINE_UNAUTHORIZED"

    # A non-ASCII token must be refused like any wrong one, not crash compare_digest.
    with pytest.raises(HTTPException) as exc:
        health(authorization="Bearer tökén")
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "ENGINE_UNAUTHORIZED"


def test_health_fails_closed_when_unconfigured(monkeypatch):
    monkeypatch.delenv("ENGINE_SERVICE_TOKEN", raising=False)
    with pytest.raises(HTTPException) as exc:
        health(authorization=AUTH)
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "ENGINE_NOT_CONFIGURED"


def test_health_reports_contract_and_fonts():
    payload = body_of(health(authorization=AUTH))
    assert payload["status"] == "ok"
    assert payload["ok"] is True
    assert payload["contractVersion"] == CONTRACT_VERSION
    # E1: the renderer must find fonts from the bundle, not only from the system path,
    # or the PDF silently degrades in a serverless function.
    assert payload["fontsDir"], "no DejaVu directory resolved"
    assert payload["engineVersion"] and payload["engineVersion"] != "0.0.0+unknown"
    # AU-03 (2026-10-26 audit): the fixture configures four hosts (pdf/md/html test + loopback).
    assert payload["uploadAllowlist"] == 4


def test_health_reports_the_upload_allowlist_count(monkeypatch):
    """One configured host is one allowlist entry."""
    monkeypatch.setenv("SAJU_UPLOAD_HOSTS", "only.example")

    response = health(authorization=AUTH)

    assert response.status_code == 200
    payload = body_of(response)
    assert payload["ok"] is True
    assert payload["uploadAllowlist"] == 1


def test_health_fails_when_the_upload_allowlist_is_empty(monkeypatch):
    """AU-03: an engine that refuses every render must not report healthy.

    In October `SAJU_UPLOAD_HOSTS` was unset for five days. Every `/generate` returned
    `UPLOAD_HOSTS_UNCONFIGURED`, but `/health` checked only the token and imports, so the
    probe stayed green and nothing noticed.
    """
    monkeypatch.delenv("SAJU_UPLOAD_HOSTS", raising=False)
    monkeypatch.delenv("R2_ENDPOINT", raising=False)

    response = health(authorization=AUTH)

    assert response.status_code == 503
    payload = body_of(response)
    assert payload["ok"] is False
    assert payload["code"] == "UPLOAD_HOSTS_UNCONFIGURED"
    assert payload["uploadAllowlist"] == 0
    # The house error envelope: both keys, and no secret in the message.
    assert isinstance(payload["error"], str) and payload["error"]


# ─────────────── AU-09: status mapping and the house error envelope ───────────────
#
# The October outage was five days of `UPLOAD_HOSTS_UNCONFIGURED` answered as 422. The webapp
# treats 422 as permanent ("the visitor's birth data is wrong, retrying cannot help"), so the
# engine's own misconfiguration was filed as bad input and never retried. The contract these
# tests lock: configuration/auth faults are 503, only birth-data validation is 422, and every
# error body is `{ error, code }` — never a bare string, never a missing code.


@pytest.mark.parametrize(
    "call",
    [
        lambda: health(authorization="Bearer wrong"),
        lambda: chart(chart_request(), authorization="Bearer wrong"),
        lambda: generate(generate_request(), authorization="Bearer wrong"),
        lambda: script(ScriptRequest(markdown=APPROVED_MARKDOWN), authorization="Bearer wrong"),
    ],
    ids=["health", "chart", "generate", "script"],
)
def test_an_auth_mismatch_is_a_503_with_a_code(call):
    with pytest.raises(HTTPException) as exc:
        call()
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "ENGINE_UNAUTHORIZED"


def test_a_missing_service_token_is_a_503_with_a_code(monkeypatch):
    monkeypatch.delenv("ENGINE_SERVICE_TOKEN", raising=False)
    with pytest.raises(HTTPException) as exc:
        generate(generate_request(), authorization=AUTH)
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "ENGINE_NOT_CONFIGURED"


@pytest.mark.parametrize(
    "upload_url, code",
    [
        ("https://evil.example/put", "UPLOAD_URL_NOT_ALLOWED"),
        ("http://pdf.test/put", "UPLOAD_URL_INSECURE"),
        ("https://user:pass@pdf.test/put", "UPLOAD_URL_INVALID"),
        ("https://pdf.test/other-bucket/x.pdf", "UPLOAD_PATH_NOT_ALLOWED"),
    ],
)
def test_upload_target_faults_are_503_with_a_code(upload_url, code, monkeypatch):
    """Every `UPLOAD_*` fault is a deployment/caller fault, not the visitor's birth data."""
    monkeypatch.setenv("SAJU_UPLOAD_BUCKET", "saju-engine-dev")
    response = generate(generate_request(uploadUrl=upload_url), authorization=AUTH)
    assert response.status_code == 503
    payload = body_of(response)
    assert payload["code"] == code
    assert set(payload) == {"error", "code"}


def test_a_storage_write_failure_is_a_503():
    assert _status_for_code("UPLOAD_FAILED") == 503


def test_only_birth_data_codes_keep_422():
    for code in (
        "INVALID_GENDER",
        "INVALID_BIRTH_DATE",
        "INVALID_BIRTH_TIME",
        "MISSING_LONGITUDE",
        "MISSING_TIMEZONE",
        "UNKNOWN_TIMEZONE",
    ):
        assert _status_for_code(code) == 422, code
    for code in ("UPLOAD_HOSTS_UNCONFIGURED", "ENGINE_UNAUTHORIZED", "CONTRACT_VERSION_MISMATCH"):
        assert _status_for_code(code) != 422, code


def _run(coro):
    import asyncio

    return asyncio.run(coro)


def test_a_bare_http_exception_still_speaks_the_house_envelope():
    """Starlette's own 404/405 carry a string detail; the client must still get `{error, code}`."""
    response = _run(_http_error_handler(None, HTTPException(status_code=404, detail="Not Found")))

    assert response.status_code == 404
    payload = body_of(response)
    assert set(payload) == {"error", "code"}
    assert isinstance(payload["error"], str) and payload["error"]
    assert payload["code"] == "NOT_FOUND"


def test_a_request_validation_error_is_422_with_a_code():
    """A malformed body is rejected by pydantic before any endpoint runs — still the envelope."""
    from fastapi.exceptions import RequestValidationError

    exc = RequestValidationError(
        [{"type": "missing", "loc": ("body", "uploadUrl"), "msg": "Field required", "input": {}}]
    )
    response = _run(_validation_error_handler(None, exc))

    assert response.status_code == 422
    payload = body_of(response)
    assert set(payload) == {"error", "code"}
    assert payload["code"] == "INVALID_REQUEST"


def test_an_unexpected_exception_is_a_500_in_the_house_envelope():
    response = _run(_unexpected_error_handler(None, RuntimeError("boom with birth data")))

    assert response.status_code == 500
    payload = body_of(response)
    assert set(payload) == {"error", "code"}
    assert payload["code"] == "INTERNAL_ERROR"
    # Never the exception message: it can embed birth data.
    assert "boom" not in payload["error"]


def test_health_makes_no_network_calls(monkeypatch):
    """Cheap by contract: an uptime monitor hits this every minute."""
    import api.index as svc

    class _NoNetwork:
        def open(self, *args, **kwargs):  # noqa: ANN002, ANN003
            raise AssertionError("health must not open a network connection")

    def no_urlopen(*args, **kwargs):  # noqa: ANN002, ANN003
        raise AssertionError("health must not call urllib.request.urlopen")

    monkeypatch.setattr(svc, "_UPLOAD_OPENER", _NoNetwork())
    monkeypatch.setattr(urllib.request, "urlopen", no_urlopen)

    payload = body_of(health(authorization=AUTH))

    assert payload["ok"] is True
    assert payload["uploadAllowlist"] == 4


# ─────────────────────────────── /chart facts ───────────────────────────────


def test_chart_returns_the_known_correct_rm_chart():
    payload = body_of(chart(chart_request(), authorization=AUTH))

    assert [(p["stem"], p["branch"]) for p in payload["pillars"]] == [
        ("甲", "戌"), ("癸", "酉"), ("辛", "丑"), ("乙", "未"),
    ]
    assert [p["label"] for p in payload["pillars"]] == ["Year", "Month", "Day", "Hour"]
    assert payload["dayMaster"]["char"] == "辛"
    assert payload["dayMaster"]["element"] == "Metal"
    assert payload["dayMaster"]["polarity"] == "Yin"
    assert payload["strength"]
    assert payload["favorableElement"] == "Water"
    assert payload["favorableProvenance"]


def test_element_balance_percentages_sum_to_100():
    balance = body_of(chart(chart_request(), authorization=AUTH))["elementBalance"]
    assert set(balance) == {"Wood", "Fire", "Earth", "Metal", "Water"}
    assert abs(sum(balance.values()) - 100.0) < 0.5


def test_chart_surfaces_the_hour_boundary_caveat():
    """RM's birth sits seconds from a branch boundary; the reading must say so."""
    caveats = body_of(chart(chart_request(), authorization=AUTH))["caveats"]
    assert any("boundary" in c.lower() for c in caveats), caveats


def test_lucky_cues_come_from_the_engine_table():
    cues = body_of(chart(chart_request(), authorization=AUTH))["luckyCues"]
    assert cues["direction"] == "north"  # Water
    assert "black" in cues["colors"]
    assert cues["numbers"] == ["1", "6"]


# ─────────────────────────────── /chart rejections ───────────────────────────────


@pytest.mark.parametrize(
    "field, value, code",
    [
        ("gender", "X", "INVALID_GENDER"),
        ("birthDate", "12/09/1994", "INVALID_BIRTH_DATE"),
        ("birthTime", "1:28 PM", "INVALID_BIRTH_TIME"),
    ],
)
def test_chart_rejects_bad_input(field, value, code):
    response = chart(chart_request(**{field: value}), authorization=AUTH)
    assert response.status_code == 422
    assert body_of(response)["code"] == code


def test_chart_refuses_to_geocode_when_longitude_is_missing():
    """E2: never fall back to a live Nominatim lookup — it silently changes the chart."""
    response = chart(chart_request(longitude=None), authorization=AUTH)
    assert response.status_code == 422
    assert body_of(response)["code"] == "MISSING_LONGITUDE"


def test_chart_requires_a_timezone_or_offset():
    response = chart(chart_request(timezone=None, utcOffset=None), authorization=AUTH)
    assert response.status_code == 422
    assert body_of(response)["code"] == "MISSING_TIMEZONE"


def test_chart_rejects_a_wrong_contract_version():
    """A contract mismatch is a caller bug, not birth data: 400, never the permanent 422."""
    response = chart(chart_request(contractVersion=99), authorization=AUTH)
    assert response.status_code == 400
    assert body_of(response)["code"] == "CONTRACT_VERSION_MISMATCH"


# ─────────────────────────────── /generate ───────────────────────────────


def generate_request(**overrides) -> GenerateRequest:
    payload = {
        "contractVersion": CONTRACT_VERSION,
        "kind": "single",
        "tier": "deep",
        "uploadUrl": "http://127.0.0.1:9/never-listens",
        "profileA": RM,
    }
    payload.update(overrides)
    return GenerateRequest(**payload)


def test_generate_requires_auth():
    with pytest.raises(HTTPException) as exc:
        generate(generate_request(), authorization=None)
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "ENGINE_UNAUTHORIZED"


def test_generate_rejects_a_wrong_contract_version():
    response = generate(generate_request(contractVersion=99), authorization=AUTH)
    assert response.status_code == 400
    assert body_of(response)["code"] == "CONTRACT_VERSION_MISMATCH"


def test_generate_rejects_an_unknown_kind():
    response = generate(generate_request(kind="triple"), authorization=AUTH)
    assert response.status_code == 400
    assert body_of(response)["code"] == "INVALID_KIND"


def test_generate_rejects_a_tier_that_does_not_belong_to_the_kind():
    response = generate(generate_request(tier="basic"), authorization=AUTH)
    assert response.status_code == 400
    assert body_of(response)["code"] == "INVALID_TIER"

    response = generate(
        generate_request(kind="compat", tier="essential", profileB=RM), authorization=AUTH
    )
    assert response.status_code == 400
    assert body_of(response)["code"] == "INVALID_TIER"


def test_generate_requires_two_people_for_a_compatibility_reading():
    response = generate(generate_request(kind="compat", tier="deep"), authorization=AUTH)
    assert response.status_code == 400
    assert body_of(response)["code"] == "COMPAT_NEEDS_TWO_PROFILES"


def test_generate_rejects_bad_birth_data_before_touching_the_upload():
    response = generate(
        generate_request(profileA={k: v for k, v in RM.items() if k != "longitude"}),
        authorization=AUTH,
    )
    assert response.status_code == 422
    assert body_of(response)["code"] == "MISSING_LONGITUDE"


def test_generate_renders_the_reading_when_asked(monkeypatch):
    """With `htmlUploadUrl`, the engine PUTs the web document beside the PDF.

    The web document is the artefact the client reads and can save as one file; it is rendered
    from the same markdown as the PDF, so the two cannot disagree about a word.
    """
    import api.index as svc

    uploaded: dict = {}

    def fake_upload(artifact, url, *, content_type="application/pdf", timeout=60.0):
        uploaded[str(url)] = (artifact.read_bytes(), content_type)

    monkeypatch.setattr(svc, "_upload", fake_upload)
    response = generate(
        generate_request(uploadUrl="https://pdf.test/put", mdUploadUrl="https://md.test/put",
                         htmlUploadUrl="https://html.test/put"),
        authorization=AUTH,
    )
    assert response.status_code == 200, body_of(response)

    body = body_of(response)
    assert set(uploaded) == {"https://pdf.test/put", "https://md.test/put", "https://html.test/put"}

    document, content_type = uploaded["https://html.test/put"]
    assert content_type.startswith("text/html")
    assert document.startswith(b"<!DOCTYPE html")
    # Self-contained and private, which is what makes it safe to serve and to download.
    assert b"noindex" in document
    assert b"<script" not in document and b"<link " not in document
    assert b'name="viewport"' in document
    # Integrity metadata for the reading travels with the PDF's.
    assert body["htmlBytes"] == len(document)
    assert body["htmlSha256"] and len(body["htmlSha256"]) == 64


def test_generate_renders_the_reading_for_a_compatibility_report(monkeypatch):
    """A compatibility order gets the same reading a single-chart order gets.

    The two-chart reading renders through the very same `build_pdf` /
    `markdown_to_html(web=True)` as every other tier — `md_to_saju_compat_pdf.py` is a thin wrapper
    over that renderer — so there was never a reason to withhold the web document. But the engine
    returned `html_path=None` for `kind="compat"`, and the webapp did not ask for one either, so the
    compat product shipped a PDF and no reading. Owner, 2026-10-17: *"I see html reports essential and
    deep but not in comparability reports."*
    """
    import api.index as svc

    uploaded: dict = {}

    def fake_upload(artifact, url, *, content_type="application/pdf", timeout=60.0):
        uploaded[str(url)] = (artifact.read_bytes(), content_type)

    monkeypatch.setattr(svc, "_upload", fake_upload)
    response = generate(
        generate_request(kind="compat", tier="basic",
                         profileB={**RM, "fullName": "Arun", "gender": "F",
                                   "birthDate": "1992-03-20", "birthTime": "14:00"},
                         uploadUrl="https://pdf.test/put",
                         htmlUploadUrl="https://html.test/put"),
        authorization=AUTH,
    )
    assert response.status_code == 200, body_of(response)

    body = body_of(response)
    assert set(uploaded) == {"https://pdf.test/put", "https://html.test/put"}
    document, content_type = uploaded["https://html.test/put"]
    assert content_type.startswith("text/html")
    assert document.startswith(b"<!DOCTYPE html")
    # Self-contained and private, exactly like the single-chart reading.
    assert b"noindex" in document
    assert b"<script" not in document and b"<link " not in document
    assert b'name="viewport"' in document
    # It really is the two-chart document: both partners and the composite score are in it.
    assert "Kim Nam-joon" in document.decode("utf-8")
    assert "Arun" in document.decode("utf-8")
    assert "Compatibility Reading" in document.decode("utf-8")
    # Integrity metadata travels with the PDF's, so a caller can tell "not uploaded" from "not asked".
    assert body["htmlBytes"] == len(document)
    assert body["htmlSha256"] and len(body["htmlSha256"]) == 64


def test_a_failed_web_document_upload_still_delivers_the_report(monkeypatch):
    """Best-effort, like the markdown: losing the reading must not lose the order.

    The response says `htmlSha256: null`, so a caller can tell "not uploaded" from "not asked
    for" without guessing.
    """
    import api.index as svc
    from fastapi import HTTPException

    def fake_upload(artifact, url, *, content_type="application/pdf", timeout=60.0):
        if content_type.startswith("text/html"):
            raise HTTPException(status_code=502, detail="storage refused the document")

    monkeypatch.setattr(svc, "_upload", fake_upload)
    response = generate(
        generate_request(uploadUrl="https://pdf.test/put", htmlUploadUrl="https://html.test/put"),
        authorization=AUTH,
    )
    assert response.status_code == 200, body_of(response)
    body = body_of(response)
    assert body["htmlSha256"] is None and body["htmlBytes"] is None
    assert body["sha256"], "the PDF still reported its own integrity metadata"


def test_a_reading_only_request_needs_no_pdf_upload(monkeypatch):
    """AU-29 (2026-10-26 audit): a sample keeps the reading and discards the PDF.

    Requiring a PDF upload target meant a sample rendered, uploaded a PDF nobody keeps, and
    failed if that throwaway upload failed. The contract now accepts a reading-only request:
    `uploadUrl` is optional, the response is about the reading, and there is no PDF metadata
    to describe because no PDF was requested.
    """
    import api.index as svc

    uploaded: dict = {}

    def fake_upload(artifact, url, *, content_type="application/pdf", timeout=60.0):
        uploaded[str(url)] = (artifact.read_bytes(), content_type)

    monkeypatch.setattr(svc, "_upload", fake_upload)
    response = generate(
        generate_request(tier="sample", uploadUrl=None, htmlUploadUrl="https://html.test/put"),
        authorization=AUTH,
    )
    assert response.status_code == 200, body_of(response)

    body = body_of(response)
    assert list(uploaded) == ["https://html.test/put"], "the discarded PDF was never uploaded"
    document, content_type = uploaded["https://html.test/put"]
    # The exact string the webapp presigns (AU-37), so the signature cannot mismatch.
    assert content_type == "text/html; charset=utf-8"
    assert document.startswith(b"<!DOCTYPE html")
    assert body["htmlBytes"] == len(document)
    assert body["htmlSha256"] and len(body["htmlSha256"]) == 64
    # No PDF was requested, so there is no PDF to report integrity metadata for.
    assert body["sha256"] is None and body["bytes"] is None


def test_a_failed_reading_upload_is_an_html_specific_failure(monkeypatch):
    """AU-29: when the reading is the only artefact, losing it fails the request.

    It must not answer 200 with `htmlBytes: null` and leave the caller to discover the loss
    through `headObject` — that surfaced as `UPLOAD_NOT_VERIFIED`, which says nothing about the
    reading. A real storage rejection is `HTML_UPLOAD_FAILED`, and the URL stays out of the body.
    """
    import api.index as svc

    def open_fails(request, timeout=60.0):
        raise urllib.error.HTTPError(request.full_url, 403, "SignatureDoesNotMatch", {}, None)

    monkeypatch.setattr(svc._UPLOAD_OPENER, "open", open_fails)
    response = generate(
        generate_request(tier="sample", uploadUrl=None, htmlUploadUrl="https://html.test/put"),
        authorization=AUTH,
    )
    assert response.status_code == 502
    payload = body_of(response)
    assert payload["code"] == "HTML_UPLOAD_FAILED"
    assert "html.test" not in payload["error"], "the presigned URL leaked into the error message"


def test_generate_still_requires_some_upload_target():
    """A render nobody can retrieve is not a render: at least one artefact target is required."""
    response = generate(generate_request(uploadUrl=None), authorization=AUTH)
    assert response.status_code == 400
    assert body_of(response)["code"] == "MISSING_UPLOAD_URL"


def test_no_web_document_is_rendered_unless_asked_for(monkeypatch):
    """A caller that does not ask pays nothing for it — and the response says so."""
    import api.index as svc

    uploaded: dict = {}

    def fake_upload(artifact, url, *, content_type="application/pdf", timeout=60.0):
        uploaded[str(url)] = content_type

    monkeypatch.setattr(svc, "_upload", fake_upload)
    response = generate(generate_request(uploadUrl="https://pdf.test/put"), authorization=AUTH)
    assert response.status_code == 200, body_of(response)
    assert list(uploaded) == ["https://pdf.test/put"]
    assert body_of(response)["htmlSha256"] is None


def test_generate_surfaces_an_upload_failure_without_leaking_the_url():
    """The render succeeds; the upload target is unreachable. The error must be clean."""
    response = generate(generate_request(tier="sample"), authorization=AUTH)
    assert response.status_code in (502, 500)
    payload = body_of(response)
    assert payload["code"] in ("UPLOAD_FAILED", "RENDER_FAILED")
    assert "never-listens" not in payload["error"], "the presigned URL leaked into the error message"


# ─────────────────────── upload allowlist (SSRF guard) ───────────────────────


def test_generate_refuses_an_upload_url_on_an_unlisted_host():
    """AU-09: a storage-target fault is a 503, never a 422 the webapp records as bad birth data."""
    response = generate(generate_request(uploadUrl="https://evil.example/put"), authorization=AUTH)
    assert response.status_code == 503
    payload = body_of(response)
    assert payload["code"] == "UPLOAD_URL_NOT_ALLOWED"
    assert "evil.example" not in payload["error"], "the target host leaked into the error"


def test_generate_refuses_plain_http_to_a_remote_host():
    response = generate(generate_request(uploadUrl="http://pdf.test/put"), authorization=AUTH)
    assert response.status_code == 503
    assert body_of(response)["code"] == "UPLOAD_URL_INSECURE"


def test_generate_refuses_an_upload_url_with_embedded_credentials():
    response = generate(
        generate_request(uploadUrl="https://user:pass@pdf.test/put"), authorization=AUTH
    )
    assert response.status_code == 503
    assert body_of(response)["code"] == "UPLOAD_URL_INVALID"


def test_generate_refuses_a_markdown_upload_to_an_unlisted_host():
    response = generate(
        generate_request(mdUploadUrl="https://evil.example/put"), authorization=AUTH
    )
    assert response.status_code == 503
    assert body_of(response)["code"] == "UPLOAD_URL_NOT_ALLOWED"


def test_generate_fails_closed_without_an_upload_allowlist(monkeypatch):
    monkeypatch.delenv("SAJU_UPLOAD_HOSTS", raising=False)
    monkeypatch.delenv("R2_ENDPOINT", raising=False)
    response = generate(generate_request(uploadUrl="https://pdf.test/put"), authorization=AUTH)
    assert response.status_code == 503
    assert body_of(response)["code"] == "UPLOAD_HOSTS_UNCONFIGURED"


def test_the_r2_endpoint_is_itself_an_allowlist(monkeypatch):
    monkeypatch.delenv("SAJU_UPLOAD_HOSTS", raising=False)
    monkeypatch.setenv("R2_ENDPOINT", "https://account.r2.cloudflarestorage.com")
    assert _validate_upload_url("https://account.r2.cloudflarestorage.com/bucket/x.pdf") is None
    assert _validate_upload_url("https://other.r2.cloudflarestorage.com/bucket/x.pdf") == (
        "UPLOAD_URL_NOT_ALLOWED"
    )


def test_the_r2_endpoint_allows_virtual_hosted_bucket_urls(monkeypatch):
    # The webapp's S3 client presigns virtual-hosted style: the bucket is a subdomain of the
    # endpoint, not a path segment. Setting R2_ENDPOINT alone must cover those URLs.
    monkeypatch.delenv("SAJU_UPLOAD_HOSTS", raising=False)
    monkeypatch.setenv("R2_ENDPOINT", "https://account.r2.cloudflarestorage.com")
    monkeypatch.setenv("SAJU_UPLOAD_BUCKET", "bucket")
    assert _validate_upload_url("https://bucket.account.r2.cloudflarestorage.com/x.pdf") is None
    assert _validate_upload_url("https://a.b.account.r2.cloudflarestorage.com/x.pdf") == (
        "UPLOAD_URL_NOT_ALLOWED"
    )
    assert _validate_upload_url("https://bucket.other.r2.cloudflarestorage.com/x.pdf") == (
        "UPLOAD_URL_NOT_ALLOWED"
    )


def test_endpoint_suffix_match_requires_a_pinned_bucket(monkeypatch):
    monkeypatch.delenv("SAJU_UPLOAD_HOSTS", raising=False)
    monkeypatch.delenv("SAJU_UPLOAD_BUCKET", raising=False)
    monkeypatch.setenv("R2_ENDPOINT", "https://account.r2.cloudflarestorage.com")
    assert _validate_upload_url("https://any.account.r2.cloudflarestorage.com/x.pdf") == (
        "UPLOAD_BUCKET_UNCONFIGURED"
    )


def test_generate_scopes_uploads_to_the_configured_bucket(monkeypatch):
    monkeypatch.setenv("SAJU_UPLOAD_BUCKET", "saju-engine-dev")
    assert _validate_upload_url("https://pdf.test/saju-engine-dev/reports/x.pdf") is None
    assert _validate_upload_url("https://pdf.test/other-bucket/x.pdf") == "UPLOAD_PATH_NOT_ALLOWED"


def test_bucket_scope_accepts_a_virtual_hosted_bucket(monkeypatch):
    monkeypatch.delenv("SAJU_UPLOAD_HOSTS", raising=False)
    monkeypatch.setenv("R2_ENDPOINT", "https://account.r2.cloudflarestorage.com")
    monkeypatch.setenv("SAJU_UPLOAD_BUCKET", "saju-engine-dev")
    assert _validate_upload_url(
        "https://saju-engine-dev.account.r2.cloudflarestorage.com/reports/x.pdf"
    ) is None
    assert _validate_upload_url(
        "https://other-bucket.account.r2.cloudflarestorage.com/reports/x.pdf"
    ) == "UPLOAD_PATH_NOT_ALLOWED"


def test_the_smoke_tool_presigns_exactly_like_the_webapp(monkeypatch):
    """AU-03: the smoke must sign the URL shape the engine is really sent.

    `src/lib/r2.ts` builds its S3 client without `forcePathStyle`, so the bucket is the first
    host label. The smoke tool used to sign path-style, which the engine would have accepted —
    it exercised a target production never uses, so it could pass while a real render failed.
    """
    if str(PROJECT_ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT / "tools"))
    import smoke_compat_reading as smoke  # noqa: PLC0415

    cfg = smoke.R2Config(
        endpoint="https://account.r2.cloudflarestorage.com",
        bucket="saju-engine-dev",
        access_key_id="AKIAEXAMPLE",
        secret_access_key="not-a-real-secret",
    )
    url = smoke.presign("PUT", "smoke/compat-basic-1.pdf", cfg)

    # Virtual-hosted: the bucket is a subdomain, and there is no bucket path segment.
    assert url.startswith("https://saju-engine-dev.account.r2.cloudflarestorage.com/smoke/")
    assert "/saju-engine-dev/" not in url
    assert "X-Amz-Signature=" in url

    # The allowlist production actually configures: the virtual-hosted host, nothing else.
    monkeypatch.delenv("R2_ENDPOINT", raising=False)
    monkeypatch.delenv("SAJU_UPLOAD_BUCKET", raising=False)
    monkeypatch.setenv("SAJU_UPLOAD_HOSTS", "saju-engine-dev.account.r2.cloudflarestorage.com")
    assert _validate_upload_url(url) is None

    # The old path-style shape — the same object, the same credentials — is refused.
    path_style = (
        "https://account.r2.cloudflarestorage.com/saju-engine-dev/smoke/compat-basic-1.pdf"
        "?X-Amz-Signature=deadbeef"
    )
    assert _validate_upload_url(path_style) == "UPLOAD_URL_NOT_ALLOWED"


# ─────────────────────── request-size and field bounds ───────────────────────


def test_script_request_caps_markdown_length():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ScriptRequest(markdown="x" * 1_000_001)


def test_profile_rejects_out_of_range_coordinates():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ChartRequest(**{**RM, "longitude": 200})
    with pytest.raises(ValidationError):
        ChartRequest(**{**RM, "latitude": -91})


def test_body_size_middleware_rejects_an_oversized_content_length():
    import asyncio

    from api.index import DEFAULT_MAX_REQUEST_BYTES, MaxBodySizeMiddleware

    seen = {"ran": False}
    sent = []

    async def app(scope, receive, send):  # pragma: no cover - must not be reached
        seen["ran"] = True

    async def receive():  # pragma: no cover - must not be reached
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "headers": [(b"content-length", str(DEFAULT_MAX_REQUEST_BYTES + 1).encode())],
    }
    asyncio.run(MaxBodySizeMiddleware(app)(scope, receive, send))

    assert seen["ran"] is False
    assert sent[0]["status"] == 413
    assert json.loads(sent[1]["body"])["code"] == "REQUEST_TOO_LARGE"


def test_body_size_middleware_counts_a_chunked_body():
    import asyncio

    from api.index import DEFAULT_MAX_REQUEST_BYTES, MaxBodySizeMiddleware

    seen = {"ran": False}
    sent = []

    async def app(scope, receive, send):  # pragma: no cover - must not be reached
        seen["ran"] = True
        await receive()

    async def receive():
        return {
            "type": "http.request",
            "body": b"x" * (DEFAULT_MAX_REQUEST_BYTES + 1),
            "more_body": False,
        }

    async def send(message):
        sent.append(message)

    asyncio.run(MaxBodySizeMiddleware(app)({"type": "http", "headers": []}, receive, send))

    # No content-length, so the app is entered and the limit is enforced while it reads:
    # that is the path this test exists for.
    assert seen["ran"] is True
    assert sent[0]["status"] == 413
    assert json.loads(sent[1]["body"])["code"] == "REQUEST_TOO_LARGE"



# ─────────────────────────────── /script (the audio summary) ───────────────────────────────

APPROVED_MARKDOWN = """## Kiran — Deep Destiny Report

## Chart at a Glance

Day Master: Im (Yang Water, 壬水). Strength: Very Strong.

## Day Master Portrait

You meet the world with the patience of deep water. 丙午 sits in the year.

## Timing: Major Luck & Annual Windows

2026 leans toward your favourable element. 2027 is a year to build.

## Practical Guidance Summary

- Lean into Fire tones.
- Rest in the Metal months.

## Closing Note

Water finds its level. That is the whole of it.

## Sources & Limits

- knowledge/09-interpretation-method.md
"""


def test_script_requires_a_token():
    with pytest.raises(HTTPException) as exc:
        script(ScriptRequest(markdown=APPROVED_MARKDOWN), authorization=None)
    assert exc.value.status_code == 503
    assert exc.value.detail["code"] == "ENGINE_UNAUTHORIZED"


def test_script_derives_a_spoken_script_from_the_approved_markdown():
    payload = body_of(script(ScriptRequest(markdown=APPROVED_MARKDOWN), authorization=AUTH))
    spoken = payload["script"]

    assert payload["stats"]["chars"] == len(spoken)
    assert payload["stats"]["words"] > 10
    # Every promised section is narrated...
    for chapter in ("Chart at a Glance", "Day Master Portrait",
                    "Practical Guidance Summary", "Closing Note"):
        assert chapter in spoken
    # ...and reference material is not.
    assert "Sources & Limits" not in spoken
    # Hanja is translated, not deleted: the clause keeps its subject and its meaning.
    assert "Bing O sits in the year." in spoken
    # No markup, no citations, no stray glyphs.
    for marker in ("|", "**", "#", "knowledge/", "壬"):
        assert marker not in spoken


def test_script_returns_chunks_that_fit_a_tts_request():
    payload = body_of(script(ScriptRequest(markdown=APPROVED_MARKDOWN), authorization=AUTH))
    assert payload["chunks"], "expected at least one chunk"
    assert all(len(c) <= 2000 for c in payload["chunks"])


def test_script_is_deterministic():
    first = body_of(script(ScriptRequest(markdown=APPROVED_MARKDOWN), authorization=AUTH))
    second = body_of(script(ScriptRequest(markdown=APPROVED_MARKDOWN), authorization=AUTH))
    assert first["script"] == second["script"]


def test_script_rejects_a_wrong_contract_version():
    response = script(ScriptRequest(contractVersion=99, markdown=APPROVED_MARKDOWN), authorization=AUTH)
    assert response.status_code == 400
    assert body_of(response)["code"] == "CONTRACT_VERSION_MISMATCH"


def test_script_rejects_empty_text():
    response = script(ScriptRequest(markdown="   "), authorization=AUTH)
    assert response.status_code == 400
    assert body_of(response)["code"] == "EMPTY_MARKDOWN"


def test_script_is_empty_when_the_report_promises_no_audio():
    """A compatibility report, say. No audio is the honest answer, not a fallback script."""
    payload = body_of(script(ScriptRequest(markdown="## Career & Wealth\n\nBody.\n"), authorization=AUTH))
    assert payload["script"] == ""
    assert payload["chunks"] == []
    assert payload["stats"]["chars"] == 0


def test_an_unknown_birth_time_reaches_the_engine():
    """R-07: `timeKnown` used to stop at the label, and the chart got a noon hour pillar."""
    data = body_of(chart(chart_request(timeKnown=False, birthTime="12:00"), authorization=AUTH))
    assert [p["label"] for p in data["pillars"]] == ["Year", "Month", "Day"]
    assert any("birth time is unknown" in c for c in data["caveats"])
    # The placeholder time changes nothing.
    other = body_of(chart(chart_request(timeKnown=False, birthTime=""), authorization=AUTH))
    assert other["pillars"] == data["pillars"]
