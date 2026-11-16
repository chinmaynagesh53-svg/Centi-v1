"""Report annotation progress for a Centi V1 annotation working file.

Usage:
    python scripts/annotation_progress.py data/annotations/annotations.csv
    python scripts/annotation_progress.py WORKFILE --json report.json --markdown report.md

Prints a Markdown report. --json / --markdown also save it; existing files are never
overwritten. The report holds counts, comment IDs and problem descriptions only, never
comment text. Everything runs locally.

Exit codes: 0 = report produced (problems, if any, are listed in it), 1 = output file
already exists or the working file has missing columns, 2 = the file could not be read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    TARGET_PER_CELL, AnnotationFileError, progress,
)
from scripts.validate_dataset import (  # noqa: E402
    SENTIMENT_LABELS, SUPPORTED_LANGUAGES, DatasetReadError, load_dataset,
)

TOTAL_LABELS = {
    "collected": "Collected comments",
    "annotated": "Annotated (at least one annotator label)",
    "independently_reviewed": "Independently reviewed (two different annotators)",
    "agreements": "  of which annotators agree",
    "disagreements": "  of which annotators disagree",
    "adjudicated": "Adjudicated (final label set)",
    "approved": "Approved and valid (usable for training)",
    "approved_single_review": "  of which single-reviewed only",
    "approval_blocked": "Marked approved but blocked by a problem",
    "pending_review": "Pending review",
    "rejected": "Rejected",
    "invalid_status": "Invalid review_status (not counted as reviewed)",
    "uncertain": "Flagged uncertain",
    "missing_or_unsupported_language": "Missing or unsupported language (not counted as reviewed)",
    "records_with_problems": "Records with at least one problem",
}


def render_markdown(report: dict) -> str:
    t = report["totals"]
    lines = ["# Centi V1 annotation progress", "",
             "Counts only; no comment text. Only records under 'Approved and valid' are training examples.",
             "", "## Totals", "", "| Measure | Count |", "|---|---:|"]
    lines += [f"| {TOTAL_LABELS[k]} | {t[k]} |" for k in TOTAL_LABELS]

    lines += ["", "## By language", "", "| Language | Collected | Annotated | Approved | Single-reviewed |",
              "|---|---:|---:|---:|---:|"]
    lines += [f"| {lg} | {r['collected']} | {r['annotated']} | {r['approved']} | {r['approved_single_review']} |"
              for lg, r in report["by_language"].items()]

    target = report["target_per_cell"]
    lines += ["", f"## Approved records by language and label (target {target} per cell)", "",
              "Each cell: approved / remaining to target.", "",
              "| Language | " + " | ".join(SENTIMENT_LABELS) + " |", "|---|" + "---:|" * len(SENTIMENT_LABELS)]
    for lg in SUPPORTED_LANGUAGES:
        cells = [f"{report['approved_by_language_and_label'][lg][lb]} / {report['remaining_to_target'][lg][lb]}"
                 for lb in SENTIMENT_LABELS]
        lines.append(f"| {lg} | " + " | ".join(cells) + " |")

    gaps = report["gaps"]
    empty = [f"{g['language']}/{g['label']}" for g in gaps if g["status"] == "empty"]
    below = [f"{g['language']}/{g['label']} ({g['approved']})" for g in gaps if g["status"] == "below target"]
    lines += ["", "## Gaps", "",
              f"- Empty combinations ({len(empty)}): {', '.join(empty) or 'none'}",
              f"- Below target ({len(below)}): {', '.join(below) or 'none'}"]

    issues = report["issues"]
    lines += ["", f"## Problems ({len(issues)})", ""]
    lines += [f"- {i['record']}: {i['problem']}" for i in issues] or ["None."]
    lines += ["", f"The {target}-per-cell target is an initial collection goal, not proof that the data is adequate."]
    return "\n".join(lines) + "\n"


def _write_new(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as f:  # "x": never overwrite
        f.write(content)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Report progress of a Centi V1 annotation working file.")
    parser.add_argument("workfile", type=Path, help="annotation working CSV")
    parser.add_argument("--json", type=Path, help="also save the report as JSON (new file)")
    parser.add_argument("--markdown", type=Path, help="also save the report as Markdown (new file)")
    parser.add_argument("--target", type=int, default=TARGET_PER_CELL, help="target per language x label")
    args = parser.parse_args(argv)

    for out in (args.json, args.markdown):
        if out and out.exists():
            print(f"ERROR: output file already exists: {out}", file=sys.stderr)
            return 1
    try:
        report = progress(load_dataset(args.workfile), target=args.target)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except AnnotationFileError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    markdown = render_markdown(report)
    print(markdown, end="")
    if args.json:
        _write_new(args.json, json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    if args.markdown:
        _write_new(args.markdown, markdown)
    return 0


if __name__ == "__main__":
    sys.exit(main())
