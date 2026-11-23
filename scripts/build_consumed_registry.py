"""Phase 2 builder for the consumed-record registry. LOCAL ONLY: the owner runs it once, outside any AI session.

Reads only the comment_id and text columns of each consumed source (and only original_text_sha256 of a
privacy_review.py redaction log). Never reads labels, split files or eval_set.csv. Writes one new
consumed_registry_v<N>.json whose bytes are consumed_registry.canonical_bytes() and which the guard's own
parser accepts. Never overwrites a file and never edits PINS. Prints counts and the file's sha256 only.

    python scripts/build_consumed_registry.py --version 1 --date 2026-12-01 --decision consumed-registry-v1 \\
        --source centi_v1_en_canonical_01 path/to/file.csv 1200 [expected_sha256] \\
        [--source ...] [--redaction-log path/to/log.csv] --output data/consumed/consumed_registry_v1.json

See docs/decisions/consumed_registry.md, "Phase 2".
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import consumed_registry as cr  # noqa: E402

COLUMNS = ["comment_id", "text"]
LOG_COLUMN = "original_text_sha256"  # privacy_review.LOG_COLUMNS: the pre-redaction text hash


class BuildError(Exception):
    """A refusal. Messages name only owner-supplied source names, never a record's ID, text or hash."""


def _check_name(path: Path) -> None:
    name = path.name.casefold()
    if name == "eval_set.csv" or "split" in name or path.suffix.casefold() != ".csv":
        raise BuildError("input is eval_set.csv, a split file or not a .csv file")


def _read(path: Path, columns: list[str], label: str) -> tuple[pd.DataFrame, str]:
    """(only these columns, sha256 of the file), parsed from the bytes that were hashed."""
    path = Path(path)
    _check_name(path)
    try:
        data = path.read_bytes()
    except OSError:
        raise BuildError(f"{label}: cannot read file") from None
    try:
        header = pd.read_csv(io.BytesIO(data), nrows=0, dtype=str, encoding="utf-8-sig").columns
        if any("split" in str(c).casefold() for c in header):
            raise BuildError(f"{label}: looks like a split file")
        if not set(columns) <= set(header) or len(set(header)) != len(header):
            raise BuildError(f"{label}: required columns missing or repeated")
        df = pd.read_csv(io.BytesIO(data), usecols=columns, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except BuildError:
        raise
    except Exception:  # a parser message could quote the file
        raise BuildError(f"{label}: not a readable UTF-8 CSV") from None
    return df, cr.sha256(data)


def build(sources, version: int, created: str, decision: str, redaction_logs=()) -> bytes:
    """sources: (name, path, expected records, expected sha256 or None). Returns the registry file's bytes."""
    if type(version) is not int or version < 1:
        raise BuildError("version must be a positive integer")
    try:
        if date.fromisoformat(created).isoformat() != created:
            raise ValueError
    except (TypeError, ValueError):
        raise BuildError("date must be YYYY-MM-DD") from None
    if not cr._SLUG.fullmatch(decision or ""):
        raise BuildError("decision must be a short name without spaces")
    if not sources:
        raise BuildError("at least one source is required")
    names = [s[0] for s in sources]
    if len(set(names)) != len(names) or not all(cr._SLUG.fullmatch(n or "") for n in names):
        raise BuildError("source names must be unique short names without spaces")

    listed, ids, texts, hashes = [], set(), [], set()
    for name, path, expected, expected_sha in sources:
        df, sha = _read(path, COLUMNS, name)
        if expected_sha is not None and sha != expected_sha.lower():
            raise BuildError(f"{name}: sha256 differs from the recorded hash")
        if type(expected) is not int or expected < 1 or len(df) != expected:
            raise BuildError(f"{name}: record count differs from the expected count")
        stable = [cr.stable_id(i) for i in df["comment_id"]]
        if not all(stable) or not all(cr._ID.fullmatch(i) for i in stable):
            raise BuildError(f"{name}: a record has an empty or invalid comment_id")
        keys = cr.match_text(df["text"])
        if not all(keys):
            raise BuildError(f"{name}: a record has empty text")
        listed.append({"name": name, "sha256": sha, "records": len(df)})
        ids.update(stable)
        texts.extend(df["text"])
    for n, path in enumerate(redaction_logs, 1):
        log, _ = _read(path, [LOG_COLUMN], f"redaction log {n}")
        if not all(cr._is_hash(h) for h in log[LOG_COLUMN]):
            raise BuildError(f"redaction log {n}: a hash is empty or invalid")
        hashes.update(log[LOG_COLUMN])
    if len({s["sha256"] for s in listed}) != len(listed):
        raise BuildError("two sources are the same file")

    exact = sorted(hashes | {cr.sha256(t.encode("utf-8")) for t in texts})
    match = sorted({cr.sha256(k.encode("utf-8")) for k in cr.match_text(texts)})
    record = {"format": cr.FORMAT, "normalisation": cr.NORMALISATION, "version": version,
              "created": {"date": created, "decision": decision},
              "sources": sorted(listed, key=lambda s: s["sha256"]),
              "ids": sorted(ids), "text_sha256": exact, "match_sha256": match,
              "counts": {"records": sum(s["records"] for s in listed), "ids": len(ids),
                         "text_sha256": len(exact), "match_sha256": len(match)}}
    raw = cr.canonical_bytes(record)
    try:
        cr._parse(raw, version)  # the guard's own validator, on the exact bytes to be written
    except cr.ConsumedGuardError as exc:
        raise BuildError(f"the guard would not accept this registry ({exc.code})") from None
    return raw


def write(raw: bytes, output: Path, version: int) -> str:
    output = Path(output)
    if output.name != f"consumed_registry_v{version}.json":
        raise BuildError(f"output must be named consumed_registry_v{version}.json")
    try:
        with open(output, "xb") as f:  # never overwrite
            f.write(raw)
    except FileExistsError:
        raise BuildError("output already exists; it is never overwritten") from None
    except OSError:
        raise BuildError("cannot create the output file (does its folder exist?)") from None
    return cr.sha256(raw)


def _source(values: list[str]):
    if len(values) not in (3, 4):
        raise BuildError("--source takes NAME PATH RECORDS [SHA256]")
    try:
        records = int(values[2])
    except ValueError:
        raise BuildError("--source RECORDS must be an integer") from None
    if len(values) == 4 and not cr._is_hash(values[3].lower()):
        raise BuildError("--source SHA256 must be 64 hex characters")
    return values[0], Path(values[1]), records, values[3] if len(values) == 4 else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", action="append", nargs="+", required=True, metavar="ARG",
                        help="NAME PATH RECORDS [SHA256]; repeat for every consumed source")
    parser.add_argument("--redaction-log", action="append", type=Path, default=[],
                        help="privacy_review.py redaction log; only original_text_sha256 is read")
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--date", required=True, help="YYYY-MM-DD")
    parser.add_argument("--decision", required=True, help="short decision name without spaces")
    parser.add_argument("--output", type=Path, required=True, help="new consumed_registry_v<N>.json")
    args = parser.parse_args(argv)
    try:
        raw = build([_source(s) for s in args.source], args.version, args.date, args.decision, args.redaction_log)
        digest = write(raw, args.output, args.version)
    except BuildError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    counts = json.loads(raw)["counts"]
    print(f"sources: {len(args.source)}; records: {counts['records']}; ids: {counts['ids']}; "
          f"text_sha256: {counts['text_sha256']}; match_sha256: {counts['match_sha256']}")
    print(f"registry file sha256: {digest}")
    print("PINS were not changed. Rebuild, confirm the hash, then add the pin by reviewed commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
