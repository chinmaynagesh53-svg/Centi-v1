"""Phase 2 builder for the consumed-record registry. LOCAL ONLY: the owner runs it once, outside any AI session.

Reads only the comment_id and text columns of each consumed source (and only original_text_sha256 of each
owner-approved redaction log in REDACTION_LOGS). Never reads labels, split files or eval_set.csv. Writes one new
consumed_registry_v<N>.json whose bytes are consumed_registry.canonical_bytes() and which the guard's own
parser accepts, plus its companion build record docs/provenance/consumed_registry_v<N>.build.json (written first;
counts, repository-relative paths and file hashes only). Never overwrites a file and never edits PINS. Prints counts,
the registry's sha256 and the companion's path only. Every input and output must be inside the repository.

    python scripts/build_consumed_registry.py --version 1 --date 2026-12-01 --decision consumed-registry-v1 \\
        --source centi_v1_en_canonical_01 path/to/file.csv 1200 [expected_sha256] \\
        [--source ...] --output data/consumed/consumed_registry_v1.json

Redaction logs are not arguments: REDACTION_LOGS is the only selection.

Before pinning, the owner runs the read-only check (Phase 2 step 5a); it reads no source or log file and never
edits PINS:

    python scripts/build_consumed_registry.py --verify --version 1

See docs/decisions/consumed_registry.md, "Phase 2".
"""

from __future__ import annotations

import argparse
import io
import json
import platform
import subprocess
import sys
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import consumed_registry as cr  # noqa: E402

COLUMNS = ["comment_id", "text"]
BUILD_FORMAT = "centi-consumed-registry-build/1"
BUILDER = "scripts/build_consumed_registry.py"
LOG_COLUMN = "original_text_sha256"  # privacy_review.LOG_COLUMNS: the pre-redaction text hash (R10 unresolved)
# The ONLY redaction logs read: (ID, path relative to ROOT, approved raw-byte sha256). Owner-approved 2026-11-25,
# docs/decisions/consumed_registry.md "Redaction-log selection". Change only by owner-approved, reviewed commit.
REDACTION_LOGS: tuple[tuple[str, str, str], ...] = (
    ("P1", "data/annotations/working/review_08_privacy_log_combined.csv",
     "c69d673f257d3b956d72ebc4f793bfa1b4b25a33186dd5dc2eec6b7ba017cd43"),
    ("P2", "data/annotations/working/twx384_02_privacy_log.csv",
     "d2b1f20897ed33196f66e855702b142853fbc4cb31a8af402b69f93b13f1ed16"),
    ("P4", "data/annotations/working/twx627_01_privacy_applied_log.csv",
     "56d1833a9a8f5d61e1e853ddb021f3953624dd2d032eb151bc29fbd955dacf3b"),
)


class BuildError(Exception):
    """A refusal. Messages name only owner-supplied source names, never a record's ID, text or hash."""


def _rel(path) -> str:
    """Repository-relative, forward slashes. Refuses a path outside ROOT, so no absolute path is ever recorded."""
    try:
        return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        raise BuildError("every input and output must be inside the repository") from None


def outputs(version: int) -> tuple[Path, Path]:
    """(registry, companion): the only places the decision allows them."""
    return (ROOT / "data" / "consumed" / f"consumed_registry_v{version}.json",
            ROOT / "docs" / "provenance" / f"consumed_registry_v{version}.build.json")


def _check_name(path: Path) -> None:
    name = path.name.casefold()
    if name == "eval_set.csv" or "split" in name or path.suffix.casefold() != ".csv":
        raise BuildError("input is eval_set.csv, a split file or not a .csv file")


def _read(path: Path, columns: list[str], label: str, expected_sha: str | None = None) -> tuple[pd.DataFrame, str]:
    """(only these columns, sha256 of the file), parsed from the bytes that were hashed and, if given, checked."""
    path = Path(path)
    _check_name(path)
    try:
        data = path.read_bytes()
    except OSError:
        raise BuildError(f"{label}: cannot read file") from None
    if expected_sha is not None and cr.sha256(data) != expected_sha.lower():  # before any parsing
        raise BuildError(f"{label}: sha256 differs from the recorded hash")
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


def _selected_logs() -> list[tuple[str, Path, str]]:
    """REDACTION_LOGS checked before any file is read: (ID, path, approved sha256)."""
    selected = REDACTION_LOGS
    if type(selected) is not tuple or not selected or not all(type(s) is tuple and len(s) == 3 for s in selected):
        raise BuildError("the approved redaction-log list is invalid")
    if not all(cr._SLUG.fullmatch(i if type(i) is str else "") and type(p) is str and p and cr._is_hash(h)
               for i, p, h in selected):
        raise BuildError("the approved redaction-log list is invalid")
    paths = [ROOT / p for _, p, _ in selected]
    if any(_rel(path) != p for (_, p, _), path in zip(selected, paths)):  # recorded as written, so it must be exact
        raise BuildError("the approved redaction-log list is invalid")
    for column in ([i for i, _, _ in selected], [str(p.resolve()).casefold() for p in paths],
                   [h for _, _, h in selected]):
        if len(set(column)) != len(column):
            raise BuildError("the approved redaction-log list repeats an ID, path or hash")
    return [(i, path, h) for (i, _, h), path in zip(selected, paths)]


def build(sources, version: int, created: str, decision: str) -> tuple[bytes, dict]:
    """sources: (name, path, expected records, expected sha256 or None). Returns (registry file bytes, evidence).

    evidence is never written into the registry: {"hash_counts": {from_source_text, from_redaction_logs, in_both,
    registry_text_sha256}} (counts only, so source-text hashes stay distinguishable from redaction-log hashes),
    "sources" and "redaction_logs" (repository-relative paths and file hashes, for the companion)."""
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
    logs = _selected_logs()
    rels = [_rel(s[1]) for s in sources]  # before any file is read

    listed, ids, texts, hashes, used, read_logs = [], set(), [], set(), [], []
    for (name, path, expected, expected_sha), rel in zip(sources, rels):
        df, sha = _read(path, COLUMNS, name, expected_sha)
        if type(expected) is not int or expected < 1 or len(df) != expected:
            raise BuildError(f"{name}: record count differs from the expected count")
        stable = [cr.stable_id(i) for i in df["comment_id"]]
        if not all(stable) or not all(cr._ID.fullmatch(i) for i in stable):
            raise BuildError(f"{name}: a record has an empty or invalid comment_id")
        keys = cr.match_text(df["text"])
        if not all(keys):
            raise BuildError(f"{name}: a record has empty text")
        listed.append({"name": name, "sha256": sha, "records": len(df)})
        used.append({"name": name, "path": rel, "sha256": sha, "records": len(df),
                     "expected_sha256": expected_sha.lower() if expected_sha is not None else None})
        ids.update(stable)
        texts.extend(df["text"])
    for log_id, path, approved in logs:
        if not path.is_file():
            raise BuildError(f"redaction log {log_id}: missing or not a regular file")
        log, _ = _read(path, [LOG_COLUMN], f"redaction log {log_id}", approved)
        if log.empty:
            raise BuildError(f"redaction log {log_id}: has no rows")
        if not all(cr._is_hash(h) for h in log[LOG_COLUMN]):
            raise BuildError(f"redaction log {log_id}: a hash is empty or invalid")
        hashes.update(log[LOG_COLUMN])
        read_logs.append({"id": log_id, "path": _rel(path), "sha256": approved})
    if len({s["sha256"] for s in listed}) != len(listed):
        raise BuildError("two sources are the same file")

    source_hashes = {cr.sha256(t.encode("utf-8")) for t in texts}
    exact = sorted(hashes | source_hashes)
    hash_counts = {"from_source_text": len(source_hashes), "from_redaction_logs": len(hashes),
                   "in_both": len(source_hashes & hashes), "registry_text_sha256": len(exact)}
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
    c = hash_counts
    if (c["from_source_text"] + c["from_redaction_logs"] - c["in_both"] != c["registry_text_sha256"]
            or record["counts"]["text_sha256"] != c["registry_text_sha256"]):
        raise BuildError("text_sha256 counts do not reconcile")
    return raw, {"hash_counts": hash_counts, "sources": used, "redaction_logs": read_logs}


def _command(version: int, created: str, decision: str, sources) -> list[str]:
    command = ["--version", str(version), "--date", created, "--decision", decision]
    for s in sources:
        command += ["--source", s["name"], s["path"], str(s["records"])]
        if s["expected_sha256"] is not None:
            command.append(s["expected_sha256"])
    return command + ["--output", _rel(outputs(version)[0])]


def companion(raw: bytes, evidence: dict, version: int, created: str, decision: str) -> bytes:
    """The committed build record: no text, label, ID or record hash. Its command uses repository-relative paths."""
    registry = _rel(outputs(version)[0])
    return cr.canonical_bytes({
        "format": BUILD_FORMAT, "version": version, "created": {"date": created, "decision": decision},
        "registry": {"path": registry, "sha256": cr.sha256(raw), "counts": json.loads(raw)["counts"]},
        "hash_counts": evidence["hash_counts"], "sources": sorted(evidence["sources"], key=lambda s: s["name"]),
        "redaction_logs": evidence["redaction_logs"],
        "builder": {"path": BUILDER, "sha256": cr.sha256(Path(__file__).read_bytes())},
        "runtime": {"python": platform.python_version(), "pandas": pd.__version__},
        "command": _command(version, created, decision, evidence["sources"])})


def write(raw: bytes, build_record: bytes, output: Path, version: int) -> tuple[str, str]:
    """Companion first, then registry; neither is overwritten and no folder is created.
    Returns (registry sha256, companion's repository-relative path)."""
    registry, record = outputs(version)
    if _rel(output) != _rel(registry):
        raise BuildError(f"output must be {_rel(registry)}")
    if registry.exists() or record.exists():
        raise BuildError("the registry or its companion already exists; neither is ever overwritten")
    if not registry.parent.is_dir() or not record.parent.is_dir():
        raise BuildError("data/consumed or docs/provenance does not exist; create it first")
    try:
        with open(record, "xb") as f:
            f.write(build_record)
    except OSError:
        raise BuildError("cannot create the companion; the registry was not written") from None
    try:
        with open(registry, "xb") as f:
            f.write(raw)
    except OSError:
        raise BuildError(f"the companion {_rel(record)} was written but the registry was not. It is left in place, "
                         "is incomplete and must not be committed or pinned") from None
    return cr.sha256(raw), _rel(record)


_COMPANION = {"format", "version", "created", "registry", "hash_counts", "sources", "redaction_logs", "builder",
              "runtime", "command"}
_NESTED = {"created": {"date", "decision"}, "registry": {"path", "sha256", "counts"},
           "hash_counts": {"from_source_text", "from_redaction_logs", "in_both", "registry_text_sha256"},
           "builder": {"path", "sha256"}, "runtime": {"python", "pandas"}}
_SOURCE = {"name", "path", "sha256", "records", "expected_sha256"}


def _repo_path(p) -> bool:
    """Repository-relative with forward slashes: no absolute path, drive letter, backslash or '..'."""
    return (type(p) is str and p != "" and not p.startswith("/") and "\\" not in p and ":" not in p
            and ".." not in p.split("/"))


def _builder_committed() -> bool:
    """The builder is tracked and unchanged against HEAD in its real repository (never the patched ROOT)."""
    repo = str(Path(__file__).resolve().parents[1])
    try:
        return all(subprocess.run(["git", "-C", repo, *args, "--", BUILDER], capture_output=True,
                                  timeout=60).returncode == 0
                   for args in (["ls-files", "--error-unmatch"], ["diff", "--quiet", "HEAD"]))
    except (OSError, subprocess.SubprocessError):
        return False


def _read_only(path: Path, what: str) -> bytes:
    if not path.is_file():
        raise BuildError(f"{what} {_rel(path)} is missing or not a regular file")
    try:
        return path.read_bytes()
    except OSError:
        raise BuildError(f"{what} {_rel(path)} cannot be read") from None


def verify(version: int) -> str:
    """Read-only check before pinning (decision 6, Phase 2 step 5a): returns the registry's sha256 or raises
    BuildError. Opens files for reading only and never edits PINS. Log files are not re-read, and a matching log hash
    never proves original_text_sha256 is a pre-redaction text hash (R10 unresolved)."""
    if type(version) is not int or version < 1:
        raise BuildError("version must be a positive integer")
    registry_path, record_path = outputs(version)
    raw = _read_only(record_path, "companion")
    try:
        c = json.loads(raw.decode("utf-8"))
        ok = (raw == cr.canonical_bytes(c) and set(c) == _COMPANION
              and all(type(c[k]) is dict and set(c[k]) == f for k, f in _NESTED.items())
              and type(c["sources"]) is list and type(c["redaction_logs"]) is list and type(c["command"]) is list
              and all(type(a) is str for a in c["command"])
              and all(type(s) is dict and set(s) == _SOURCE and type(s["name"]) is str and type(s["path"]) is str
                      and cr._is_hash(s["sha256"]) and type(s["records"]) is int
                      and s["expected_sha256"] in (None, s["sha256"]) for s in c["sources"]))
    except Exception:  # bad UTF-8, bad JSON, wrong types: the message could quote the file
        ok = False
    if not ok:
        raise BuildError("the companion is not canonical or its fields differ from the build record format")
    if c["format"] != BUILD_FORMAT or type(c["version"]) is not int or c["version"] != version:
        raise BuildError("the companion's format or version is wrong")
    reg = c["registry"]
    if reg["path"] != _rel(registry_path):
        raise BuildError("the companion's registry path is not the registry's location")
    data = _read_only(registry_path, "registry")
    digest = cr.sha256(data)
    if reg["sha256"] != digest:
        raise BuildError("the registry file's sha256 differs from the companion")
    try:
        r = cr._parse(data, version)
    except cr.ConsumedGuardError as exc:
        raise BuildError(f"the guard does not accept the registry ({exc.code})") from None
    if r["counts"] != reg["counts"] or r["created"] != c["created"]:
        raise BuildError("the registry's counts or created differ from the companion")
    if sorted(({k: s[k] for k in ("name", "sha256", "records")} for s in c["sources"]),
              key=lambda s: s["sha256"]) != r["sources"]:
        raise BuildError("the registry's sources differ from the companion")
    h = c["hash_counts"]
    if not (all(type(v) is int and v >= 0 for v in h.values()) and h["from_source_text"] + h["from_redaction_logs"]
            - h["in_both"] == h["registry_text_sha256"] == r["counts"]["text_sha256"]):
        raise BuildError("hash_counts do not reconcile with the registry")
    if c["redaction_logs"] != [{"id": i, "path": p, "sha256": s} for i, p, s in REDACTION_LOGS]:
        raise BuildError("the redaction logs differ from the approved selection")
    if not all(_repo_path(p) for p in [reg["path"], c["builder"]["path"], *(s["path"] for s in c["sources"]),
                                       *(log["path"] for log in c["redaction_logs"])]):
        raise BuildError("a recorded path is not repository-relative with forward slashes")
    by_name = {s["name"]: s for s in c["sources"]}
    order = [c["command"][i + 1] for i, a in enumerate(c["command"][:-1]) if a == "--source"]
    if (len(by_name) != len(c["sources"]) or sorted(order) != sorted(by_name)
            or c["command"] != _command(version, c["created"]["date"], c["created"]["decision"],
                                        [by_name[n] for n in order])):
        raise BuildError("the recorded command differs from the companion's own fields")
    if c["builder"] != {"path": BUILDER, "sha256": cr.sha256(Path(__file__).read_bytes())}:
        raise BuildError("the builder hash differs from the current builder")
    if not _builder_committed():
        raise BuildError(f"{BUILDER} is untracked or has uncommitted changes, or git is unavailable")
    if not all(type(v) is str and v for v in c["runtime"].values()):
        raise BuildError("the recorded runtime versions are empty")
    return digest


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
    parser.add_argument("--source", action="append", nargs="+", metavar="ARG",
                        help="NAME PATH RECORDS [SHA256]; repeat for every consumed source")
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--date", help="YYYY-MM-DD")
    parser.add_argument("--decision", help="short decision name without spaces")
    parser.add_argument("--output", type=Path, help="new data/consumed/consumed_registry_v<N>.json")
    parser.add_argument("--verify", action="store_true", help="read-only check before pinning; only with --version")
    args = parser.parse_args(argv)
    build_args = {"--source": args.source, "--date": args.date, "--decision": args.decision, "--output": args.output}
    if args.verify:
        if any(v is not None for v in build_args.values()):
            parser.error("--verify takes only --version")
        try:
            digest = verify(args.version)
        except BuildError as exc:
            print(f"NOT READY FOR PINNING: {exc}", file=sys.stderr)
            return 1
        print(f"READY FOR PINNING: registry v{args.version} sha256 {digest} "
              f"(companion {_rel(outputs(args.version)[1])})")
        return 0
    if missing := [k for k, v in build_args.items() if v is None]:
        parser.error(f"the following arguments are required: {', '.join(missing)}")
    try:
        raw, evidence = build([_source(s) for s in args.source], args.version, args.date, args.decision)
        digest, record = write(raw, companion(raw, evidence, args.version, args.date, args.decision), args.output,
                               args.version)
    except BuildError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    counts = json.loads(raw)["counts"]
    print(f"sources: {len(args.source)}; records: {counts['records']}; ids: {counts['ids']}; "
          f"text_sha256: {counts['text_sha256']}; match_sha256: {counts['match_sha256']}")
    print("text_sha256 from source text: {from_source_text}; from redaction logs: {from_redaction_logs}; "
          "in both: {in_both}; registry: {registry_text_sha256}".format(**evidence["hash_counts"]))
    print(f"registry file sha256: {digest}")
    print(f"companion build record: {record} (commit it; the registry stays local)")
    print("PINS were not changed. Rebuild, confirm the hash, then add the pin by reviewed commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
