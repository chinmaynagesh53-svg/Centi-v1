"""Start the Centi V1 web application on this computer only (http://127.0.0.1:PORT).

Usage:
    python scripts/serve_app.py --model-type xlmr --model-dir backend/trained_models/xlmr_v1
    python scripts/serve_app.py --model-type xlmr --model-dir backend/trained_models/xlmr_v1 --research

The model is loaded once at startup; nothing is downloaded and no untrained weights are ever used. The app starts
even when the model cannot be used, so its status can be read in the browser; classification is then refused.
--research serves a checkpoint without valid production provenance: every result is marked "not production".
Stop the server with Ctrl+C.
"""

from __future__ import annotations

import argparse
import logging
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # make `backend` and `scripts` importable

from backend.app.api.app import JOBS_DIR, create_app  # noqa: E402
from backend.app.models.loader import MODEL_TYPES  # noqa: E402

HOST = "127.0.0.1"  # local only, by design: there is no option to listen on other addresses


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Start the Centi V1 web app (local only).")
    parser.add_argument("--model-type", required=True, choices=sorted(MODEL_TYPES))
    parser.add_argument("--model-dir", type=Path, required=True, help="folder holding the saved model")
    parser.add_argument("--research", action="store_true",
                        help="serve a checkpoint without valid production provenance; results are NOT production")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stderr)

    # Uploads larger than 1 MB are spooled to a temporary file: keep those inside the project, not the user's TEMP.
    spool = JOBS_DIR / ".upload_tmp"
    spool.mkdir(parents=True, exist_ok=True)
    tempfile.tempdir = str(spool)

    import uvicorn  # imported here so --help works without the app dependencies

    app = create_app(args.model_type, args.model_dir, args.research)
    print(f"Centi is running at http://{HOST}:{args.port}  (Ctrl+C to stop)", file=sys.stderr)
    uvicorn.run(app, host=HOST, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())
