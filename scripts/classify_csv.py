"""Classify every comment in a CSV with a locally trained model and export the results.

Usage:
    python scripts/classify_csv.py input.csv output.csv --model-dir backend/trained_models/tfidf_logreg_v1

Exit codes:
    0 = at least one record classified (some rows may still have failed; see processing_error in the summary)
    1 = model could not be loaded, returned the wrong number of predictions, or the written output failed
        reconciliation (that output file must not be used)
    2 = input/output file problem
    3 = output written but no record was classified (every row invalid or failed; see the summary)
Rows whose prediction failed are still exported, with `processing_error` set; the summary counts them.
Everything runs locally. Only counts are printed, never comment text.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `backend` and `scripts` importable

from backend.app.models.tfidf_baseline import TfidfBaseline  # noqa: E402
from backend.app.services.csv_pipeline import process_csv  # noqa: E402
from backend.app.services.ingestion import IngestionError  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Classify a CSV of comments (local model only).")
    parser.add_argument("input_csv", type=Path)
    parser.add_argument("output_csv", type=Path, help="must not exist yet")
    parser.add_argument("--model-dir", type=Path, required=True, help="folder written by train_baseline.py")
    parser.add_argument("--text-column", default="text", help="column holding the comment text")
    args = parser.parse_args(argv)

    try:
        model = TfidfBaseline.load(args.model_dir)
    except (OSError, ValueError) as exc:
        print(f"ERROR: could not load model: {exc}", file=sys.stderr)
        return 1
    try:
        summary = process_csv(args.input_csv, args.output_csv, model, text_column=args.text_column)
    except (IngestionError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:  # model broke its contract, or the written file failed reconciliation
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2))
    if summary["classified"] == 0:  # so automation cannot report a run that classified nothing as a success
        print("ERROR: no record was classified; see processing_error in the summary and output", file=sys.stderr)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
