#!/usr/bin/env python3
"""Convenience wrapper for the deterministic parts of the workflow.

This does not create layout_plan.json automatically; the agent must generate or
edit the plan after visual analysis.

Theme: nothing is applied by default — the plan's colours are reproduced 1:1.
Pass ``--theme report`` (or ``--theme-file X.json``) only when a themed deck was
asked for; the theme then fills the style gaps of new/placeholder elements while
explicit plan colours stay untouched. Run ``apply_theme_injection.py`` on the
plan first when the whole palette should be mapped.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def run(cmd):
    print("+", " ".join(map(str, cmd)))
    argv = [str(c) for c in cmd]
    if argv[0].endswith(".py"):
        argv = [sys.executable, *argv]
    subprocess.check_call(argv)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("--work", type=Path, default=Path("work"))
    parser.add_argument("--plan", type=Path, default=None)
    parser.add_argument("--theme", type=str, default=None,
                        help="optional built-in theme name (e.g. report); omitted = faithful source colours")
    parser.add_argument("--theme-file", type=Path, default=None, help="JSON overrides for the theme")
    parser.add_argument("--skip-preprocess", action="store_true", help="reuse existing work/normalized.png")
    args = parser.parse_args()

    scripts = Path(__file__).parent
    work = args.work
    work.mkdir(parents=True, exist_ok=True)
    theme_args = []
    theme = None if (args.theme or "").lower() == "none" else args.theme
    if theme:
        theme_args += ["--theme", theme]
    if args.theme_file:
        theme_args += ["--theme-file", str(args.theme_file)]

    normalized = work / "normalized.png"
    meta = work / "source_meta.json"
    if not args.skip_preprocess or not normalized.exists():
        run([scripts / "preprocess_image.py", args.input, "--out", normalized, "--meta", meta, "--sharpen"])

    plan = args.plan or work / "layout_plan.json"
    if not plan.exists():
        print(f"\nStop: create {plan} from the normalized image, then rerun with --plan {plan}.")
        print(f"Analysis helpers: {scripts / 'zoom_tiles.py'} (ruler zoom tiles), "
              f"{scripts / 'detect_regions.py'} (box candidates).")
        return

    assets = work / "assets"
    run([scripts / "validate_plan.py", plan])
    run([scripts / "crop_assets.py", normalized, plan, "--out", assets])
    run([scripts / "plan_to_svg.py", plan, "--assets", assets, "--out", work / "reconstruction.svg", *theme_args])
    run([scripts / "plan_to_pptx.py", plan, "--assets", assets, "--out", work / "reconstructed.pptx", *theme_args])
    run([scripts / "render_preview.py", plan, "--assets", assets, "--out", work / "preview.png",
         "--compare", normalized, "--compare-out", work / "qa_compare.png"])
    run([scripts / "visual_qa.py", "--plan", plan, "--svg", work / "reconstruction.svg",
         "--pptx", work / "reconstructed.pptx",
         "--source-preview", normalized, "--generated-preview", work / "preview.png",
         "--out", work / "qa_report.md"])
    print(f"\nDone. See {work}")


if __name__ == "__main__":
    main()
