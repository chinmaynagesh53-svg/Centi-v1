"""BLOCKED: trains the TF-IDF + Logistic Regression baseline on a labelled dataset CSV.

Every call refuses before reading anything, until consumed evaluation records can be reliably excluded.
Exit code: always 1 (refused).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `backend` and `scripts` importable

from backend.app.models.tfidf_baseline import TfidfBaseline  # noqa: E402
from scripts.eval_pipeline import TRAINING_BLOCKED  # noqa: E402
from scripts.validate_dataset import MIN_TRAINING_ROWS, DatasetReadError, load_dataset  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    print(f"REFUSED: {TRAINING_BLOCKED}", file=sys.stderr)  # before parsing, so --help shows the reason too
    return 1
    parser = argparse.ArgumentParser(description="Train the TF-IDF + Logistic Regression baseline.")
    parser.add_argument("csv_path", type=Path, help="labelled CSV: comment_id,text,language,sentiment")
    parser.add_argument("output_dir", type=Path, help="new folder for model.joblib and metadata.json")
    parser.add_argument("--allow-small", action="store_true",
                        help=f"train even with fewer than {MIN_TRAINING_ROWS} rows (pipeline testing only)")
    args = parser.parse_args(argv)

    try:
        df = load_dataset(args.csv_path)
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if len(df) < MIN_TRAINING_ROWS and not args.allow_small:
        print(f"ERROR: only {len(df)} rows (< {MIN_TRAINING_ROWS}); this looks like a smoke-test set. "
              "Use --allow-small only to test the pipeline.", file=sys.stderr)
        return 1
    try:
        model = TfidfBaseline.train(df)
        model.save(args.output_dir, training_rows=len(df))
    except (ValueError, FileExistsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Trained on {len(df)} rows; saved to {args.output_dir}. Not evaluated.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
