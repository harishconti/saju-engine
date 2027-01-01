#!/usr/bin/env python3
"""Write the markdown behind the public compatibility demos.

Mina and Daniel are invented, and so are their birth details. The demos are
public, so they must never be built from a client's chart.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from saju_engine.compat_report import generate_compat_report  # noqa: E402
from saju_engine.engine import compute_chart  # noqa: E402

MINA = dict(name="Mina", gender="F", year=1992, month=4, day=17, hour=9, minute=20,
            city="Busan", longitude=129.08, utc_offset=9.0)
DANIEL = dict(name="Daniel", gender="M", year=1994, month=2, day=23, hour=15, minute=40,
              city="London", longitude=-0.13, utc_offset=0.0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="directory for the markdown")
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    mina, daniel = compute_chart(**MINA), compute_chart(**DANIEL)
    for tier in ("basic", "deep"):
        (out / f"demo-compat-{tier}.md").write_text(
            generate_compat_report(mina, daniel, "Mina", "Daniel", tier=tier), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
