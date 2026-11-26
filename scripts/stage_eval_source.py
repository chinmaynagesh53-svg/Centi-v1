"""Stage one evaluation source CSV as a new master record file v3 (all rows pending) and log it. Prerequisite P10.

Usage:
    python scripts/stage_eval_source.py SOURCE.csv MASTER_OUT.csv --log STAGING_LOG.csv --sdr-id SDR-xxx
        --batch-prefix PREFIX --source-platform TEXT --text-column COL [--post-date-column COL]
        [--label-column COL] --original-collection-date (YYYY-MM-DD|unknown) --acquisition-date YYYY-MM-DD
        [--sdr-dir DIR]

Every source row becomes one master v3 row (docs/evaluation/templates/fresh_v1_en_400_template_v3.csv, in order):
record_id <PREFIX>-<source data row number, 6 digits>; comment_text copied byte for byte; language en;
source_reference <first 12 hex of the source file SHA-256>:<row>; collection_date the post-date column value, or
`unknown` when blank or when no post-date column is named; source_sentiment_label the label column copied
unchanged (never inspected, counted, compared or printed, and never used to choose, order or drop rows) or empty;
duplicate_screen_status, privacy_review_status and inclusion_status `pending`; every other column empty.
The whole source is refused (no row is dropped) if any text is empty, any post date is not exactly a real,
non-future YYYY-MM-DD, a named column is missing, or any record ID or text is consumed (no override).
Duplicate screening is a separate later step.

The source decision record <DIR>/<SDR-ID>.md (default docs/decisions/sources) must be APPROVED; only its record ID,
status and collection-method lines are read (convert_master_v3.collection_method), never its usage terms.

STAGING_LOG.csv (under data/) is append-only: position,batch_prefix,source_decision_record_id,source_file_sha256,
row_count,master_file,staged_on,text_column,post_date_column,label_column. A source whose SHA-256 or batch prefix is
already logged is refused. The collection-order key of a record is (log position, source row number): sources in
staging order, then rows in source file order (protocol section 2, "Selection order").

Prints counts only, the master path, the log position, the data-use notice and the usage-terms line. MASTER_OUT
must not exist and must be under data/ (not data/samples/). Refuses everything until the consumed registry is
activated (docs/decisions/consumed_registry.md).

Exit codes: 0 = staged, 1 = refused (nothing written), 2 = an input could not be read.
"""

from __future__ import annotations

import argparse
import csv
import io
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from backend.app.services.annotation import DATA_USE_NOTICE  # noqa: E402
from scripts import consumed_registry as cr  # noqa: E402
from scripts import export_annotations  # noqa: E402
from scripts.convert_master_v3 import MASTER_V3_COLUMNS, collection_method  # noqa: E402
from scripts.dataset_manifest import text_sha256  # noqa: E402
from scripts.export_annotations import location_problem  # noqa: E402
from scripts.validate_dataset import DatasetReadError, load_dataset  # noqa: E402

LOG_COLUMNS = ["position", "batch_prefix", "source_decision_record_id", "source_file_sha256", "row_count",
               "master_file", "staged_on", "text_column", "post_date_column", "label_column"]
PREFIX = re.compile(r"[A-Z][A-Z0-9]{1,15}")
ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
PENDING_COLUMNS = ("duplicate_screen_status", "privacy_review_status", "inclusion_status")


def iso_date(value: str, unknown_ok: bool = False) -> str:
    """value if it is exactly a real, non-future YYYY-MM-DD (or `unknown` when allowed), else ValueError."""
    if unknown_ok and value == "unknown":
        return value
    try:
        if ISO_DATE.fullmatch(value) and date.fromisoformat(value) <= date.today():
            return value
    except ValueError:
        pass
    raise ValueError("not a YYYY-MM-DD date that is not in the future")


def read_rows(data: bytes) -> list[list[str]]:
    """All CSV rows, header first, as strings. Blank lines are kept (as []) so nothing is skipped silently."""
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True))


def build_master(rows: list[list[str]], source_sha: str, a: argparse.Namespace) -> pd.DataFrame:
    """The master v3 frame, one row per source data row in source order. Raises ValueError to refuse the source."""
    header, body = rows[0] if rows else [], rows[1:]
    named = [c for c in (a.text_column, a.post_date_column, a.label_column) if c is not None]
    if len(set(named)) != len(named) or len(set(header)) != len(header):
        raise ValueError("the named columns must be different, and the source header must not repeat a name")
    if missing := [c for c in named if c not in header]:
        raise ValueError(f"source column(s) not found: {missing}")
    if not body:
        raise ValueError("the source has no data rows")
    if bad := [n for n, r in enumerate(body, 1) if len(r) != len(header)]:
        raise ValueError(f"source data row(s) {bad[:20]} have the wrong number of fields")
    col = {c: header.index(c) for c in named}
    out = []
    for n, r in enumerate(body, 1):
        text = r[col[a.text_column]]
        if not text.strip():
            raise ValueError(f"source data row {n} has empty text; the whole source is refused")
        posted = r[col[a.post_date_column]] if a.post_date_column else ""
        try:
            posted = iso_date(posted) if posted.strip() else "unknown"
        except ValueError:
            raise ValueError(f"source data row {n}: post date is not YYYY-MM-DD, blank, or is in the future") from None
        row = dict.fromkeys(MASTER_V3_COLUMNS, "")
        row.update(record_id=f"{a.batch_prefix}-{n:06d}", comment_text=text, text_sha256=text_sha256(text),
                   language="en", source_decision_record_id=a.sdr_id, source_platform=a.source_platform,
                   source_reference=f"{source_sha[:12]}:{n}", collection_date=posted,
                   original_collection_date=a.original_collection_date, acquisition_date=a.acquisition_date,
                   source_sentiment_label=r[col[a.label_column]] if a.label_column else "",
                   **dict.fromkeys(PENDING_COLUMNS, "pending"))
        out.append(row)
    return pd.DataFrame(out, columns=MASTER_V3_COLUMNS, dtype=str)


def read_log(path: Path) -> tuple[bytes, list[list[str]]]:
    """(raw bytes, data rows) of the staging log; (b"", []) if it does not exist. ValueError if it is not intact."""
    if not path.exists():
        return b"", []
    raw = path.read_bytes()
    rows = read_rows(raw)
    if not rows or rows[0] != LOG_COLUMNS or any(len(r) != len(LOG_COLUMNS) for r in rows[1:]):
        raise ValueError("the staging log does not have exactly the staging-log columns")
    if [r[0] for r in rows[1:]] != [str(i) for i in range(1, len(rows))]:
        raise ValueError("the staging log positions are not 1..n")
    return raw, rows[1:]


def publish_master(out: pd.DataFrame, dest: Path) -> None:
    """publish_csv's pattern (temp beside dest, read back, check, os.link) for master columns, which
    cr.require_frame does not recognise; the guard is applied with require_clean instead. Raises on failure."""
    fd, name = tempfile.mkstemp(prefix=f".{dest.name}.", suffix=".tmp.csv", dir=dest.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            out.to_csv(f, index=False)
            f.flush()
            os.fsync(f.fileno())
        written = load_dataset(tmp)
        if list(written.columns) != MASTER_V3_COLUMNS or len(written) != len(out) or not written.equals(out) \
                or list(written["record_id"]) != list(out["record_id"]):
            raise ValueError("written master file does not match the records to publish")
        if problem := location_problem(dest):
            raise ValueError(problem)
        cr.require_clean(written["record_id"], written["comment_text"])  # again, on what is published
        os.link(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def append_log(path: Path, old: bytes, entry: list[str]) -> None:
    """Append one row: temp file beside the log holding the old bytes plus the row, re-validated, then os.replace."""
    line = io.StringIO()
    csv.writer(line, lineterminator="\n").writerow(entry)
    head = old if old else ",".join(LOG_COLUMNS).encode("utf-8") + b"\n"
    new = head + (b"" if head.endswith(b"\n") else b"\n") + line.getvalue().encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp.csv", dir=path.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        rows = read_log(tmp)[1]
        if rows[-1] != entry or (path.read_bytes() if path.exists() else b"") != old:
            raise ValueError("the staging log changed or did not validate after the update")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    p = argparse.ArgumentParser(description="Stage one evaluation source CSV as a master record file v3.")
    p.add_argument("source", type=Path, help="source CSV")
    p.add_argument("master_out", type=Path, help="new master record file v3 to create, under data/")
    p.add_argument("--log", type=Path, required=True, help="append-only staging log CSV, under data/")
    p.add_argument("--sdr-id", required=True, help="approved source decision record ID (SDR-...)")
    p.add_argument("--batch-prefix", required=True, help="record ID prefix: A-Z then 1-15 of A-Z/0-9")
    p.add_argument("--source-platform", required=True, help="short kind of source; no URL")
    p.add_argument("--text-column", required=True)
    p.add_argument("--post-date-column")
    p.add_argument("--label-column", help="source-supplied label column, copied unchanged and never inspected")
    p.add_argument("--original-collection-date", required=True, help="YYYY-MM-DD or unknown")
    p.add_argument("--acquisition-date", required=True, help="YYYY-MM-DD")
    p.add_argument("--sdr-dir", type=Path, default=ROOT / "docs" / "decisions" / "sources")
    a = p.parse_args(argv)

    try:
        if not PREFIX.fullmatch(a.batch_prefix):
            raise ValueError("--batch-prefix must be A-Z followed by 1-15 characters of A-Z or 0-9")
        platform = a.source_platform
        if not platform.strip() or platform != platform.strip() or "://" in platform or "\n" in platform:
            raise ValueError("--source-platform must be a short single-line category without a URL")
        iso_date(a.acquisition_date)
        iso_date(a.original_collection_date, unknown_ok=True)
        if a.master_out.exists():
            raise ValueError(f"output file already exists: {a.master_out}")
        for path in (a.master_out, a.log):
            if problem := location_problem(path):
                raise ValueError(problem)
        if a.master_out.resolve() == a.log.resolve():
            raise ValueError("the master file and the staging log must be different files")
        collection_method(a.sdr_dir, a.sdr_id)  # APPROVED record check only; the value is not used here
        cr.load()
        old_log, logged = read_log(a.log)
        raw = a.source.read_bytes()
        source_sha = cr.sha256(raw)
        if any(r[3] == source_sha for r in logged):
            raise ValueError("this source file (same SHA-256) is already in the staging log")
        if any(r[1] == a.batch_prefix for r in logged):
            raise ValueError("this batch prefix is already in the staging log")
        master = build_master(read_rows(raw), source_sha, a)
        cr.require_clean(master["record_id"], master["comment_text"])  # whole source, before anything is written
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        print(f"ERROR: cannot read input: {type(exc).__name__}", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"ERROR: {exc}; nothing written", file=sys.stderr)
        return 1

    position = len(logged) + 1
    master_file = a.master_out.resolve().relative_to(export_annotations.DATA_DIR.resolve()).as_posix()
    entry = [str(position), a.batch_prefix, a.sdr_id, source_sha, str(len(master)), master_file,
             date.today().isoformat(), a.text_column, a.post_date_column or "", a.label_column or ""]
    cr.require_unchanged(a.source, source_sha, "source_changed")
    try:
        publish_master(master, a.master_out)
    except FileExistsError:
        print(f"ERROR: output file already exists: {a.master_out}; nothing written", file=sys.stderr)
        return 1
    except (OSError, ValueError, DatasetReadError) as exc:
        print(f"ERROR: staging failed, no master file created: {exc}", file=sys.stderr)
        return 1
    try:
        append_log(a.log, old_log, entry)
    except BaseException as exc:  # the log is the order of record: no master file may exist without its entry
        a.master_out.unlink(missing_ok=True)
        if not isinstance(exc, (OSError, ValueError, csv.Error, cr.ConsumedGuardError)):
            raise
        print(f"ERROR: staging log update failed, master file removed; nothing written ({type(exc).__name__})",
              file=sys.stderr)
        return 1

    print(f"Rows staged: {len(master)}")
    print(f"Post dates unknown: {int((master['collection_date'] == 'unknown').sum())}")
    print(f"Master file: {a.master_out}")
    print(f"Staging log position: {position}")
    print(DATA_USE_NOTICE)
    print(f"Usage terms recorded in {a.sdr_id}; this is not a claim of permission.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
