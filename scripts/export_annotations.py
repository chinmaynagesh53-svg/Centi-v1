"""Export approved records from an annotation working file to the canonical training CSV.

Usage:
    python scripts/export_annotations.py data/annotations/annotations.csv data/datasets/centi_v1.csv
    python scripts/export_annotations.py WORKFILE OUTPUT.csv --include-single-reviewed

Writes comment_id,text,language,sentiment (sentiment = adjudicated label) for records that
are approved and pass every check. Text is copied exactly. Single-reviewed records are left
out unless --include-single-reviewed is given. The data-use notice is printed (the CSV's columns are
fixed). The output file must not exist yet and must
resolve to a location under this repository's data/ folder (Git-ignored), never data/samples/.

It refuses the whole file if any record is consumed, and every file until the consumed registry is
activated (docs/decisions/consumed_registry.md).

Exit codes: 0 = exported, 1 = refused (nothing approved, output exists or is in a
tracked location, missing columns), 2 = the file could not be read.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import (  # noqa: E402
    ANNOTATION_SCHEMA_3, DATA_USE_NOTICE, AnnotationFileError, assess, export_canonical, schema_of,
)
from scripts import consumed_registry as cr  # noqa: E402
from scripts.validate_dataset import DatasetReadError, load_dataset, validate  # noqa: E402


DATA_DIR = ROOT / "data"


def location_problem(path: Path) -> str | None:
    """Exports may only land inside data/ (Git-ignored), never data/samples/.

    Checks the resolved path, so '..' and symlinks/junctions are followed first.
    Windows paths compare case-insensitively. Unresolvable paths are refused.
    """
    try:
        resolved = path.resolve()
        data = DATA_DIR.resolve()
    except (OSError, RuntimeError, ValueError):
        return "the output path cannot be resolved safely"
    if resolved == data or not resolved.is_relative_to(data) or resolved.is_relative_to(data / "samples"):
        return "the output must be a file under data/ (not data/samples/), which Git ignores"
    return None


def publish_csv(out: pd.DataFrame, dest: Path,
                check: Callable[[pd.DataFrame], list[str]] | None = None) -> None:
    """Create dest with exactly `out`, or leave no file at dest at all.

    Writes a temporary file beside dest, reads it back and validates it (with `check`, which
    returns error messages, or by default the canonical dataset validator), then hard-links it
    to dest. os.link refuses an existing dest (also one created after the earlier existence
    check) and is atomic on NTFS and POSIX file systems. Where hard links are unsupported
    it raises OSError instead of falling back to a non-atomic copy. The temporary file is
    always removed. Raises OSError or ValueError on any failure, and cr.ConsumedGuardError before
    publishing if a record is consumed or the registry is not activated.
    """
    cr.require_frame(out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp.csv", dir=dest.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            out.to_csv(f, index=False)
            f.flush()
            os.fsync(f.fileno())
        written = load_dataset(tmp)
        errors = check(written) if check else validate(written)[0]
        if not errors and not written.equals(out):
            errors = ["written file does not match the records to publish"]
        if errors:
            raise ValueError("written file failed validation: " + "; ".join(errors))
        if problem := location_problem(dest):  # re-check: the folder may have changed since main()
            raise ValueError(problem)
        cr.require_frame(written)  # again, on what is published: the registry may have changed meanwhile
        os.link(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Export approved annotations to the canonical CSV.")
    parser.add_argument("workfile", type=Path, help="annotation working CSV")
    parser.add_argument("output", type=Path, help="new canonical CSV to create")
    parser.add_argument("--include-single-reviewed", action="store_true",
                        help="also export records approved by a single annotator")
    args = parser.parse_args(argv)

    if args.output.exists():
        print(f"ERROR: output file already exists: {args.output}", file=sys.stderr)
        return 1
    if problem := location_problem(args.output):
        print(f"ERROR: {problem}", file=sys.stderr)
        return 1
    try:
        df, source_sha = cr.read_checked(args.workfile)
        if schema_of(df.columns) == ANNOTATION_SCHEMA_3:
            raise ValueError(f"{ANNOTATION_SCHEMA_3} files hold evaluation sources only and are never exported "
                             "for training")
        state, issues = assess(df)
        out = export_canonical(df, include_single_review=args.include_single_reviewed)
        cr.require_distinct(out["comment_id"], out["text"])
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (AnnotationFileError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    single = int(state["single"].sum())
    skipped_single = 0 if args.include_single_reviewed else single
    print(f"Records in working file: {len(df)}")
    print(f"Approved and valid: {int(state['approved'].sum())} (single-reviewed: {single})")
    if skipped_single:
        print(f"Single-reviewed records left out: {skipped_single} (use --include-single-reviewed to add them)")
    print(f"Not exported (pending, rejected, blocked or invalid): {len(df) - int(state['approved'].sum())}")
    print(f"Problems in working file: {len(issues)} (run annotation_progress.py for details)")
    if out.empty:
        print("ERROR: no records to export; nothing written", file=sys.stderr)
        return 1

    cr.require_unchanged(args.workfile, source_sha)
    try:
        publish_csv(out, args.output)
    except FileExistsError:
        print(f"ERROR: output file already exists: {args.output}; nothing written", file=sys.stderr)
        return 1
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: export failed, no output file created: {exc}", file=sys.stderr)
        return 1
    print(f"Exported {len(out)} records to {args.output}")
    print(DATA_USE_NOTICE)
    print("Next: validate it with scripts/validate_dataset.py before any evaluation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
