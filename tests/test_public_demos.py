"""The demos in apps/web/public/demo/ are public. They must never carry a client."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "apps" / "web" / "public" / "demo"
HTML = sorted(DEMO.glob("*.html"))


def _commands(script: Path) -> str:
    return "\n".join(ln for ln in script.read_text(encoding="utf-8").splitlines()
                     if not ln.lstrip().startswith("#"))


def test_demo_script_never_reads_client_files():
    assert "candidates_horoscope" not in _commands(ROOT / "tools/regen/demos.sh")
    assert "public/demo" not in _commands(ROOT / "tools/regen/pdfs.sh")


def test_compat_demos_are_the_invented_couple():
    for tier in ("basic", "deep"):
        title = re.search(r"<title>(.*?)</title>",
                          (DEMO / f"demo-compat-{tier}.html").read_text(encoding="utf-8"), re.DOTALL)
        assert title and "Mina" in title[1] and "Daniel" in title[1]


@pytest.mark.parametrize("path", HTML, ids=lambda p: p.name)
def test_demo_reads_cleanly(path):
    text = re.sub(r"<[^>]+>", "", path.read_text(encoding="utf-8"))
    assert "\ufffd" not in text
    for fault in ("the you ", "requires reader confirmation", "same annual pillar"):
        assert fault not in text, fault
