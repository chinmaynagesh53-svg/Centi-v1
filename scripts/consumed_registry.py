"""The consumed-record guard: no record of a consumed dataset may enter a new dataset or evaluation.

ACTIVATED: PINS holds registry v1 (owner-authorized 2026-11-25). See docs/decisions/consumed_registry.md.

A match on any one of three keys refuses the whole input (nothing is dropped, and there is no override):
- stable ID: the comment_id trimmed, NFC and casefolded;
- exact text: sha256 of the unmodified UTF-8 text;
- match key (NORMALISATION): sha256 of the normalised text, see match_text().

Trust comes only from PINS below. No argument, environment variable, sidecar or "latest" file can replace it.
A registry file is hashed and parsed from the same bytes. The registry in force is the union of every pinned
version, so a later version can only add records. Refusals carry a fixed code and explanation, never a record's
ID, text, label or fingerprint.

Registry file (canonical_bytes(); consumed_registry_v<version>.json):
    format, normalisation, version
    created   {date: YYYY-MM-DD, decision: slug}
    sources   [{name: slug, sha256, records}], sorted by sha256
    ids, text_sha256, match_sha256    each sorted and unique
    counts    {records (sum over sources), ids, text_sha256, match_sha256}
"""

from __future__ import annotations

import functools
import hashlib
import html
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))  # make `backend` and `scripts` importable

from scripts.validate_dataset import DatasetReadError, load_dataset, normalise_for_duplicates  # noqa: E402

# The ONLY trusted registries: ((1, "<file sha256>"), (2, "<file sha256>"), ...). Append by owner-approved,
# reviewed commit; never remove one, never compute one from the file being checked.
PINS: tuple[tuple[int, str], ...] = ((1, "501943e79a03bef79943f539378f9f4de3d5b4404ed09a3e69f4237770e19ef5"),)
REGISTRY_DIR = ROOT / "data" / "consumed"
FORMAT = "centi-consumed-registry/1"
NORMALISATION = "centi-match/1"  # any change to match_text() needs a new version and a new registry

HISTORICAL_RETIRED = ("This historical evaluation reader is retired: its records are consumed and must never be "
                      "read for validation or evaluation again.")
EXTERNAL_SCORING_RETIRED = ("External-prediction scoring is retired because the model's training data cannot be "
                            "verified. Only eval_pipeline.py evaluate may score a model.")

REASONS = {
    "registry_unavailable": "a pinned consumed registry is missing or unreadable",
    "registry_empty": "a consumed registry holds no records",
    "registry_invalid": "a consumed registry is malformed",
    "registry_untrusted": "a consumed registry does not match its source-code pin",
    "registry_version_unknown": "a consumed registry has an unknown format, version or normalisation",
    "duplicate_id": "a record ID occurs more than once",
    "duplicate_fingerprint": "a text fingerprint occurs more than once",
    "source_changed": "a source file changed after it was checked",
    "dataset_changed": "the dataset changed after it was checked",
    "consumed_match": "the input holds at least one consumed record, so the whole input is refused",
    "fingerprint_empty": "a record has no ID or text that can be checked",
    "trust_config_invalid": "the consumed registry is not activated, or its source-code pins are invalid",
    "guard_failed": "the consumed-record check could not be completed",
}

_INVISIBLE = dict.fromkeys([0x00AD, *range(0x200B, 0x2010), *range(0x202A, 0x202F), 0x2060, *range(0x2066, 0x206A),
                            0xFE0E, 0xFE0F, 0xFEFF])
_HEX64 = re.compile(r"[0-9a-f]{64}")
_SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,119}")
_ID = re.compile(r"[^\s@/:]{1,128}")  # an internal comment_id: never a handle or a link
_LISTS = ("ids", "text_sha256", "match_sha256")
_FIELDS = {"format", "normalisation", "version", "created", "sources", "counts", *_LISTS}
# Columns that hold a record's text, and columns that hold an exact-text fingerprint (the redaction log).
_TEXT_COLUMNS = ("text", "original_text", "Comment (original text)", "Comment", "Review (original text)")
_OPTIONAL_TEXT_COLUMNS = ("redacted_text",)  # blank unless the decision is 'redact'
_HASH_COLUMNS = ("original_text_sha256", "new_text_sha256")


class ConsumedGuardError(Exception):
    """A refusal. Deliberately not a ValueError: handlers for bad input must not swallow or relabel it."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(f"{code}: {REASONS[code]}")


@dataclass(frozen=True)
class Registry:
    identity: dict  # version and file hashes only
    ids: frozenset = field(repr=False)
    texts: frozenset = field(repr=False)
    matches: frozenset = field(repr=False)


def _fail_closed(fn):
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ConsumedGuardError:
            raise
        except Exception:  # an unexpected failure is never zero matches; its message could quote a record
            raise ConsumedGuardError("guard_failed") from None
    return run


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_id(value: str) -> str:
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", value).strip().casefold())


def match_text(texts) -> list[str]:
    """centi-match/1, in order: the existing duplicate key (NFC, whitespace, casefold), HTML-unescape once,
    NFKC, remove the fixed invisible characters, casefold, NFKC, collapse whitespace and trim.
    Starting from the existing key means this can never match less than the duplicate check does."""
    if not (texts := list(texts)):
        return []
    keys = []
    for text in normalise_for_duplicates(pd.Series(texts, dtype=object)):
        text = unicodedata.normalize("NFKC", html.unescape(text)).translate(_INVISIBLE).casefold()
        keys.append(" ".join(unicodedata.normalize("NFKC", text).split()))
    return keys


def canonical_bytes(record: dict) -> bytes:
    """The only accepted encoding, so the owner can rebuild a file byte for byte. Also rules out repeated keys."""
    return (json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8")


def _require(ok, code: str = "registry_invalid") -> None:
    if not ok:
        raise ConsumedGuardError(code)


def _is_hash(value) -> bool:
    return type(value) is str and _HEX64.fullmatch(value) is not None


def _parse(raw: bytes, version: int) -> dict:
    _require(raw.strip(), "registry_empty")
    try:
        r = json.loads(raw.decode("utf-8"))
        _require(type(r) is dict and {"format", "normalisation", "version"} <= set(r))
        _require(r["format"] == FORMAT and r["normalisation"] == NORMALISATION
                 and type(r["version"]) is int and r["version"] == version, "registry_version_unknown")
        _require(set(r) == _FIELDS)
        created, sources, counts = r["created"], r["sources"], r["counts"]
        _require(type(created) is dict and set(created) == {"date", "decision"}
                 and all(type(v) is str for v in created.values()) and _SLUG.fullmatch(created["decision"])
                 and date.fromisoformat(created["date"]).isoformat() == created["date"])
        _require(type(sources) is list and type(counts) is dict and set(counts) == {"records", *_LISTS}
                 and all(type(v) is int for v in counts.values()) and all(type(r[k]) is list for k in _LISTS))
        _require(sources and all(r[k] for k in _LISTS), "registry_empty")
        for s in sources:
            _require(type(s) is dict and set(s) == {"name", "sha256", "records"} and type(s["name"]) is str
                     and _SLUG.fullmatch(s["name"]) and _is_hash(s["sha256"])
                     and type(s["records"]) is int and s["records"] > 0)
        hashes = [s["sha256"] for s in sources]
        _require(hashes == sorted(set(hashes)))
        _require(all(type(i) is str and _ID.fullmatch(i) and i == stable_id(i) for i in r["ids"]))
        _require(all(_is_hash(h) for k in _LISTS[1:] for h in r[k]))
        for key in _LISTS:
            _require(len(set(r[key])) == len(r[key]), "duplicate_id" if key == "ids" else "duplicate_fingerprint")
            _require(r[key] == sorted(r[key]) and counts[key] == len(r[key]))
        _require(counts["records"] == sum(s["records"] for s in sources)
                 and counts["ids"] <= counts["records"] and counts["match_sha256"] <= counts["text_sha256"])
        _require(raw == canonical_bytes(r))
    except ConsumedGuardError:
        raise
    except Exception:  # bad UTF-8, bad JSON, wrong types: the message could quote the file
        raise ConsumedGuardError("registry_invalid") from None
    return r


@_fail_closed
def load() -> Registry:
    """The union of every pinned version. Read afresh on every check, so a later change is always seen."""
    pins = PINS
    _require(type(pins) is tuple and pins and all(type(p) is tuple and len(p) == 2 for p in pins),
             "trust_config_invalid")
    _require([p[0] for p in pins] == list(range(1, len(pins) + 1)) and all(type(p[0]) is int for p in pins)
             and all(_is_hash(p[1]) for p in pins) and len({p[1] for p in pins}) == len(pins),
             "trust_config_invalid")
    parts = []
    for version, pinned in pins:
        try:
            raw = (REGISTRY_DIR / f"consumed_registry_v{version}.json").read_bytes()
        except OSError:
            raise ConsumedGuardError("registry_unavailable") from None
        _require(sha256(raw) == pinned, "registry_untrusted")  # before parsing, on the bytes that are parsed
        parts.append(_parse(raw, version))
    return Registry({"version": len(pins), "sha256": [p[1] for p in pins]},
                    *(frozenset().union(*(r[key] for r in parts)) for key in _LISTS))


@_fail_closed
def require_clean(ids=(), texts=(), hashes=()) -> dict:
    """Refuse unless no ID, text or exact-text hash is consumed. Returns the registry identity."""
    registry = load()
    ids, texts, hashes = list(ids), list(texts), list(hashes)
    _require(all(type(v) is str for v in (*ids, *texts, *hashes)), "guard_failed")
    _require(all(_is_hash(h) for h in hashes), "guard_failed")
    stable, keys = [stable_id(i) for i in ids], match_text(texts)
    _require(all(stable) and all(keys), "fingerprint_empty")
    exact = [*hashes, *(sha256(t.encode("utf-8")) for t in texts)]
    _require(registry.ids.isdisjoint(stable) and registry.texts.isdisjoint(exact)
             and registry.matches.isdisjoint(sha256(k.encode("utf-8")) for k in keys), "consumed_match")
    return registry.identity


@_fail_closed
def require_frame(df: pd.DataFrame) -> pd.DataFrame:
    """require_clean() on EVERY row, rejected ones included. Call it before any filter, sample or split."""
    load()
    columns = set(df.columns)
    _require(len(columns) == len(df.columns), "guard_failed")
    text_columns = [c for c in _TEXT_COLUMNS if c in columns]
    _require("comment_id" in columns or text_columns, "guard_failed")  # nothing to check is not a pass
    texts = [t for c in text_columns for t in df[c]]
    texts += [t for c in _OPTIONAL_TEXT_COLUMNS if c in columns for t in df[c] if t.strip()]
    hashes = [h for c in _HASH_COLUMNS if c in columns for h in df[c] if h != ""]
    require_clean(df["comment_id"] if "comment_id" in columns else (), texts, hashes)
    return df


@_fail_closed
def require_distinct(ids, texts) -> None:
    """For records that form one dataset: no repeated ID, and no text twice under the match key."""
    ids, keys = [stable_id(i) for i in ids], match_text(texts)
    _require(len(set(ids)) == len(ids), "duplicate_id")
    _require(len(set(keys)) == len(keys), "duplicate_fingerprint")


def read_checked(path: Path) -> tuple[pd.DataFrame, str]:
    """(frame, sha256) from one read of the file. Refuses before reading it if the registry is not usable."""
    load()
    path = Path(path)
    try:
        data = path.read_bytes() if path.is_file() else None  # missing: load_dataset reports it
    except OSError:
        raise DatasetReadError(f"Cannot read file: {path}") from None
    df = load_dataset(path, data)
    require_frame(df)
    return df, sha256(data)


def load_checked(path: Path) -> pd.DataFrame:
    return read_checked(path)[0]


@_fail_closed
def require_unchanged(path: Path, expected: str, code: str = "dataset_changed") -> None:
    try:
        unchanged = sha256(Path(path).read_bytes()) == expected
    except OSError:
        unchanged = False
    _require(unchanged, code)


def guarded_cli(main):
    """A command that refuses before parsing or reading anything unless the registry is usable."""
    @functools.wraps(main)
    def run(argv: list[str] | None = None) -> int:
        try:
            load()
            return main(argv)
        except ConsumedGuardError as exc:
            print(f"REFUSED: {exc}", file=sys.stderr)
            return 1
    return run
