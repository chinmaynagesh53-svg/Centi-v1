"""Classify every comment in a CSV with a locally trained model and export the results.

Usage:
    python scripts/classify_csv.py input.csv output.csv --model-type xlmr --model-dir backend/trained_models/xlmr_v1
    python scripts/classify_csv.py --check-model --model-type xlmr --model-dir backend/trained_models/xlmr_v1

--model-type is required: the folder must hold that model type; nothing else is ever used instead.
A production run needs a valid training_provenance.json naming that exact checkpoint. Training is temporarily
blocked, so none can be created now. --research loads a checkpoint without it; the summary then says
"production": false. Neither case means the model was selected or approved for production.

Exit codes:
    0 = at least one record classified (some rows may still have failed; see processing_error in the summary);
        with --check-model: the model is ready (or research_only, with --research)
    1 = model unavailable, invalid or not production (no output file is written), returned the wrong number of
        predictions, or the written output failed reconciliation (that output file must not be used)
    2 = input/output file problem
    3 = output written but no record was classified (every row invalid or failed; see the summary)
Rows whose prediction failed are still exported, with `processing_error` set; the summary counts them.
Everything runs locally. Only counts, codes and hashes are printed or logged, never comment text.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `backend` and `scripts` importable

from backend.app.models.loader import MODEL_TYPES, ModelUnavailable, check_model, load_model, log_event  # noqa: E402
from backend.app.services.annotation import DATA_USE_NOTICE  # noqa: E402
from backend.app.services.csv_pipeline import process_csv  # noqa: E402
from backend.app.services.ingestion import IngestionError  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Classify a CSV of comments (local model only).")
    parser.add_argument("input_csv", type=Path, nargs="?")
    parser.add_argument("output_csv", type=Path, nargs="?", help="must not exist yet")
    parser.add_argument("--model-type", required=True, choices=sorted(MODEL_TYPES))
    parser.add_argument("--model-dir", type=Path, required=True, help="folder holding the saved model")
    parser.add_argument("--text-column", default="text", help="column holding the comment text")
    parser.add_argument("--check-model", action="store_true", help="only report model readiness; classify nothing")
    parser.add_argument("--research", action="store_true",
                        help="allow a checkpoint without valid production provenance; output is NOT production")
    args = parser.parse_args(argv)
    if not args.check_model and (args.input_csv is None or args.output_csv is None):
        parser.error("input_csv and output_csv are required unless --check-model is given")
    if not logging.getLogger().handlers:  # JSON log lines go to stderr; stdout stays the summary only
        logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)

    if args.check_model:
        result = check_model(args.model_dir, args.model_type, args.research)
        print(json.dumps(result, indent=2))
        return 0 if result["status"] in ("ready", "research_only") else 1

    start = time.monotonic()
    try:
        model, info = load_model(args.model_dir, args.model_type, args.research)
    except ModelUnavailable as exc:  # before process_csv, so no output file is created
        print(f"ERROR: model {exc.status} ({exc.reason}): {exc}", file=sys.stderr)
        return 1

    def finished(code: int, summary: dict | None = None) -> int:
        counts = {k: summary[k] for k in ("rows", "classified", "invalid")} if summary else {}
        log_event("run_finished", exit_code=code, model_type=args.model_type, weights_sha256=info["weights_sha256"],
                  production=info["production"], duration_seconds=round(time.monotonic() - start, 3), **counts)
        return code

    try:
        summary = process_csv(args.input_csv, args.output_csv, model, text_column=args.text_column)
    except (IngestionError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return finished(2)
    except RuntimeError as exc:  # model broke its contract, or the written file failed reconciliation
        print(f"ERROR: {exc}", file=sys.stderr)
        return finished(1)
    summary["model"] = info
    summary["data_use_notice"] = DATA_USE_NOTICE  # in the JSON, so stdout stays one parseable summary
    print(json.dumps(summary, indent=2))
    if summary["classified"] == 0:  # so automation cannot report a run that classified nothing as a success
        print("ERROR: no record was classified; see processing_error in the summary and output", file=sys.stderr)
        return finished(3, summary)
    return finished(0, summary)


if __name__ == "__main__":
    sys.exit(main())
