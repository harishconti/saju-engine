#!/usr/bin/env bash
# Rebuild everything in apps/web/public/demo/. Reads no client file, by design.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONPATH=src
# ── Public demo PDFs ──────────────────────────────────────────────────────────────
# These are served by the WEBAPP (apps/web/public/demo/), not by the legacy landing page,
# and they are rendered with the **ReportLab** backend *from the chart* — the same backend the
# deployed engine service uses (SAJU_PDF_BACKEND=reportlab).
#
# Rendering from the chart matters: the stored markdown embeds its own cover, so re-rendering
# an existing .md would freeze a stale price/wording into the public artefact forever. That is
# exactly what happened — demo-rm-essential.pdf advertised a retired "$9 intro → $19" long
# after the product sold at $19.
DEMO=apps/web/public/demo
# Render into a scratch dir and copy ONLY the PDF. `--from-chart` always writes a sidecar
# `*-engine.md` beside the output, and that markdown still carries its knowledge/ citations —
# which the PDF renderer strips but the .md does not. `public/` is served verbatim and
# robots.txt allows /demo/, so a sidecar landing there would publish internal citations.
SCRATCH=tmp/demo-render
mkdir -p "$SCRATCH"
# Both artefacts, from one chart: the web document is what a client reads, the PDF is the
# keepsake. The marketing page links the reading first — keep the two in step.
demo_rm() { # tier
  local t=$1
  python3 src/saju_html/md_to_saju_pdf.py --from-chart \
    --name "RM (Kim Nam-joon)" --gender M \
    --birth-year 1994 --birth-month 9 --birth-day 12 --birth-hour 13 --birth-minute 28 \
    --city "Seoul" --longitude 126.978 --utc-offset 9 --tier "$t" \
    --output "$SCRATCH/demo-rm-$t.pdf" >/dev/null \
    && cp "$SCRATCH/demo-rm-$t.pdf" "$DEMO/demo-rm-$t.pdf" \
    && echo "built $DEMO/demo-rm-$t.pdf  (sidecar kept in $SCRATCH)"
  python3 src/saju_html/md_to_saju_html_pdf.py --from-chart --web \
    --name "RM (Kim Nam-joon)" --gender M \
    --birth-year 1994 --birth-month 9 --birth-day 12 --birth-hour 13 --birth-minute 28 \
    --city "Seoul" --longitude 126.978 --utc-offset 9 --tier "$t" \
    --output "$DEMO/demo-rm-$t.html" >/dev/null \
    && echo "built $DEMO/demo-rm-$t.html  (the reading)"
}

demo_rm sample
demo_rm essential
demo_rm deep

# The couple is invented (tools/regen/demo_couple.py). These demos used to be copied from a
# client pair's folder, which published two private people's names and birth details on the
# marketing site. Nothing under candidates_horoscope/ may be rendered or copied into $DEMO.
#
# The PDF is rendered explicitly with `--backend reportlab`, because that is what the deployed
# service sends; the CLI's default is the Chromium backend.
python3 tools/regen/demo_couple.py --out "$SCRATCH"
demo_compat() { # tier
  local t=$1
  local args=("$SCRATCH/demo-compat-$t.md"
    --name-a Mina --name-b Daniel
    --dob-a "17 April 1992, 09:20 KST" --dob-b "23 February 1994, 15:40 GMT"
    --day-master-a 癸 --day-master-b 庚 --tier "$t")
  python3 src/saju_html/md_to_saju_compat_pdf.py "${args[@]}" --backend reportlab \
    --output "$DEMO/demo-compat-$t.pdf" >/dev/null \
    && echo "built $DEMO/demo-compat-$t.pdf"
  python3 src/saju_html/md_to_saju_compat_pdf.py "${args[@]}" --web \
    --output "$DEMO/demo-compat-$t.html" >/dev/null \
    && echo "built $DEMO/demo-compat-$t.html  (the reading)"
}
demo_compat basic
demo_compat deep
echo "built webapp demos into $DEMO"
