"""Frozen split membership: which comment_ids are train, validation and (protected) test. IDs and hashes only.

Usage:
    # ONE-TIME, separately owner-authorised: record the membership of an EXISTING frozen split. This is the only
    # code that reads protected labels (split_dataset() stratifies by label over the whole pool); it writes IDs only.
    python scripts/split_membership.py derive --dataset data/manifests/DATASET.json \
        --eval-set data/evaluation/EVAL/manifest.json --canonical data/datasets/CANONICAL.csv \
        --id split_ID --out data/splits/split_ID.json

    # Read-only: trusted file hash (TRUSTED), schema, integrity and pinned input hashes (reads no dataset row)
    python scripts/split_membership.py verify data/splits/split_ID.json

`derive` recomputes split_dataset() with the frozen manifest's seed, ratios and languages twice (on the pinned
canonical CSV and on the pinned working file's eligible pool), requires both to agree and the test part to equal
the frozen members exactly, and refuses otherwise; it never makes a different split. The artifact is written once
("x"), set read-only, and carries a sha256 of its own content. load_rows() is how training code reads the
canonical CSV afterwards: only the comment_id of a protected record is extracted.
Every entry refuses a consumed record, and everything until the consumed registry is activated
(docs/decisions/consumed_registry.md), so the historical split can be neither derived nor read again.
Exit codes: 0 = ok, 1 = refused, 2 = unreadable input.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.services.evaluation import SPLITS, find_leakage, split_dataset  # noqa: E402
from scripts import consumed_registry as cr, dataset_manifest as dm, eval_set as es  # noqa: E402
from scripts.validate_dataset import REQUIRED_COLUMNS, DatasetReadError, validate  # noqa: E402

FORMAT = "centi-split-membership/1"
SCHEMA_VERSION = 1
FIELDS = {"format", "schema_version", "artifact_id", "created_utc", "derivation", "sources", "counts", "members",
          "verified_at_creation", "integrity"}
SOURCES = ("canonical_dataset", "dataset_manifest", "eval_manifest", "eval_set_csv")
# The ONLY membership artifacts load() accepts: file sha256 -> artifact_id, pinned here in reviewed source code
# (also in logs/v1_en_split_membership_01.md), never computed from the artifact being checked. A re-signed or
# regenerated artifact has another file hash and is refused. Adding an entry is a reviewed code change.
TRUSTED = {"69045dc2ad9e42fc4df58dbae5106ce8525c3677373c2dd9b5f2593871d66cf5": "split_v1_en_01"}


class SplitMembershipError(ValueError):
    """The membership artifact is missing, invalid or does not match its pinned inputs."""


def content_sha256(record: dict) -> str:
    """sha256 of the record without its integrity block (sorted keys, compact JSON)."""
    body = {k: v for k, v in record.items() if k != "integrity"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
                          .encode("utf-8")).hexdigest()


def _hex(v) -> bool:
    return isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def derive(dataset: Path, eval_manifest: Path, canonical: Path, artifact_id: str) -> dict:
    """The membership record of the existing frozen split. READS PROTECTED LABELS: one-time, authorised use only."""
    cr.load()  # refuse before reading
    ds_raw, em_raw = dataset.read_bytes(), eval_manifest.read_bytes()
    ds, em = (json.loads(b.decode("utf-8")) for b in (ds_raw, em_raw))
    ds_sha, em_sha = cr.sha256(ds_raw), cr.sha256(em_raw)
    canonical_rows, can_sha = cr.read_checked(canonical)
    if ds.get("format") != dm.FORMAT or em.get("format") != es.FORMAT or em.get("canonical") is not True:
        raise SplitMembershipError("not a dataset manifest and a canonical frozen-set manifest")
    if problems := dm.verify(ds):
        raise SplitMembershipError("the dataset changed since its manifest: " + "; ".join(problems))
    if ds["provenance_problems"]:
        raise SplitMembershipError(f"dataset provenance is insufficient: {ds['provenance_problems']}")
    if (ds.get("evaluation_set") or {}).get("manifest_sha256") != em_sha:
        raise SplitMembershipError("the dataset manifest does not pin this frozen set")
    if can_sha not in {f["sha256"] for f in ds["files"]}:
        raise SplitMembershipError("the dataset manifest does not pin this canonical CSV")
    working = next(f for f in ds["files"] if f["role"] == "working")
    if em["source"]["sha256"] != working["sha256"]:
        raise SplitMembershipError("the frozen set was not made from this dataset manifest's working file")
    sel = em["selection"]
    seed, ratios, languages = sel["seed"], sel["ratios"], sel["languages"]
    test_ids = {m["comment_id"] for m in em["members"]}
    cr.require_clean(test_ids, hashes=[m["text_sha256"] for m in em["members"]])
    working_data = Path(working["path"]).read_bytes()
    if cr.sha256(working_data) != working["sha256"]:
        raise cr.ConsumedGuardError("dataset_changed")

    def parts(pool: pd.DataFrame) -> dict[str, list[str]]:
        pool = pool[pool["language"].isin(languages)].reset_index(drop=True)
        split = split_dataset(pool, seed=seed, ratios=ratios)
        if leaks := find_leakage(pool, split):
            raise SplitMembershipError("split leaks: " + "; ".join(leaks))
        return {p: sorted(pool.loc[(split == p).to_numpy(), "comment_id"]) for p in SPLITS}

    from_canonical = parts(canonical_rows)
    from_working = parts(es.eligible_pool(dm._working(Path(working["path"]), working_data), include_single=False))
    counts = {p: len(v) for p, v in from_canonical.items()}
    if from_canonical != from_working:
        raise SplitMembershipError("the canonical CSV and the working file's eligible pool give different splits")
    if set(from_canonical["test"]) != test_ids or counts["test"] != em["eval_csv"]["records"]:
        raise SplitMembershipError("the recomputed test part is not exactly the frozen members; nothing written")
    if (sum(counts.values()) != sel["eligible_pool"]
            or counts["train"] + counts["validation"] != sel["training_pool"]):
        raise SplitMembershipError(f"recomputed counts {counts} differ from the frozen manifest")
    record = {
        "format": FORMAT, "schema_version": SCHEMA_VERSION, "artifact_id": artifact_id,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "derivation": {"function": "backend.app.services.evaluation.split_dataset", "seed": seed, "ratios": ratios,
                       "stratified_by": "sentiment", "languages": languages,
                       "pool": "export_canonical() eligible pool (canonical CSV, cross-checked against the working "
                               "file)",
                       "note": "Reproduces the existing frozen split; no new split was made. Protected labels were "
                               "read once, for this derivation only, under the owner's authorisation."},
        "sources": {"canonical_dataset": {"path": str(canonical), "sha256": can_sha},
                    "dataset_manifest": {"path": str(dataset), "sha256": ds_sha},
                    "eval_manifest": {"path": str(eval_manifest), "sha256": em_sha},
                    "eval_set_csv": {"sha256": em["eval_csv"]["sha256"],
                                     "note": "as recorded in the frozen manifest; not opened by this derivation"}},
        "counts": counts,
        "members": from_canonical,
        "verified_at_creation": [
            "dataset manifest matches every pinned file and record; provenance check found no problems",
            "dataset manifest pins this frozen manifest and this canonical CSV",
            "split recomputed on the canonical CSV and on the working file's eligible pool: identical",
            "test part = frozen members exactly; pool and training-pool counts match the frozen manifest",
            "train, validation and test disjoint by comment_id and by normalised text"],
    }
    record["integrity"] = {"algorithm": "sha256", "content_sha256": content_sha256(record),
                           "covers": "every field except integrity (sorted keys, compact JSON)"}
    return record


def load(path: Path, trusted: bool = True) -> dict:
    """The validated membership record. Raises SplitMembershipError on any trust, schema or integrity problem.

    trusted=True (the default; train-validate, evaluate and verify use it): the file's sha256 must be pinned in
    TRUSTED for its artifact_id, checked on the same bytes that are then parsed. trusted=False is for derive's
    own tests of the schema checks only."""
    cr.load()  # refuse before reading
    try:
        data = Path(path).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if trusted and sha not in TRUSTED:
            raise SplitMembershipError(f"not a trusted split membership artifact (file sha256 {sha} is not pinned "
                                       "in split_membership.TRUSTED): refused before parsing")
        r = json.loads(data.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SplitMembershipError(f"split membership unreadable: {path}: {exc}") from None
    try:
        if trusted and r["artifact_id"] != TRUSTED[sha]:
            raise SplitMembershipError("artifact_id differs from the one pinned for this file hash")
        if not isinstance(r, dict) or set(r) != FIELDS:
            raise SplitMembershipError("fields differ from the schema (no extra fields such as text or labels)")
        if r["format"] != FORMAT or r["schema_version"] != SCHEMA_VERSION:
            raise SplitMembershipError(f"not a {FORMAT} artifact")
        if r["integrity"].get("content_sha256") != content_sha256(r):
            raise SplitMembershipError("integrity check failed: content changed since the artifact was written")
        if not (isinstance(r["artifact_id"], str) and r["artifact_id"] and isinstance(r["created_utc"], str)):
            raise SplitMembershipError("artifact_id or created_utc missing")
        m, c = r["members"], r["counts"]
        if set(m) != set(SPLITS) or set(c) != set(SPLITS):
            raise SplitMembershipError("members/counts must name exactly train, validation and test")
        for p in SPLITS:
            ids = m[p]
            if not (isinstance(ids, list) and ids and all(isinstance(i, str) and i for i in ids)
                    and ids == sorted(set(ids)) and c[p] == len(ids)):
                raise SplitMembershipError(f"{p}: IDs must be unique, sorted, non-empty and match its count")
        if set(m["train"]) & set(m["validation"]) or (set(m["train"]) | set(m["validation"])) & set(m["test"]):
            raise SplitMembershipError("LEAKAGE: an ID is in more than one part")
        if set(r["sources"]) != set(SOURCES) or not all(_hex(r["sources"][s]["sha256"]) for s in SOURCES):
            raise SplitMembershipError("sources must pin canonical dataset, dataset manifest, eval manifest and "
                                       "eval_set.csv by sha256")
        d = r["derivation"]
        if not (isinstance(d["seed"], int) and abs(sum(d["ratios"].values()) - 1) < 1e-9 and d["languages"]):
            raise SplitMembershipError("derivation seed, ratios or languages invalid")
    except (KeyError, TypeError, AttributeError) as exc:
        raise SplitMembershipError(f"split membership incomplete or corrupted: {exc!r}") from None
    cr.require_clean([i for p in SPLITS for i in r["members"][p]])
    return r


def pinned_problems(r: dict, dataset: Path | None = None, eval_manifest: Path | None = None) -> list[str]:
    """Pinned files that are missing or changed. Hashes bytes only: no file is parsed, eval_set.csv is never touched."""
    cr.load()  # refuse before reading
    src = r["sources"]
    checks = [("canonical_dataset", Path(src["canonical_dataset"]["path"])),
              ("dataset_manifest", dataset or Path(src["dataset_manifest"]["path"])),
              ("eval_manifest", eval_manifest or Path(src["eval_manifest"]["path"]))]
    return [f"{key} missing or its sha256 differs from the split membership artifact: {p}"
            for key, p in checks if not p.is_file() or dm.file_sha256(p) != src[key]["sha256"]]


# One CSV field at the start of a record (the comment_id), and the rest of a record up to its line end. Matching
# moves an index only: no substring is made for any field after the ID.
_ID = re.compile(r'"((?:[^"]|"")*)"|([^,"\r\n]*)')
_REST = re.compile(r'(?:[^"\r\n]|"[^"]*")*')


def _records(text: str):
    """(comment_id, start, end) of every non-blank CSV record in `text` (RFC 4180 quoting, as csv.reader)."""
    i, n = 0, len(text)
    while i < n:
        if text[i] in "\r\n":
            i += 1  # line end or blank line
            continue
        m = _ID.match(text, i)
        cid = m.group(2) if m.group(1) is None else m.group(1).replace('""', '"')
        end = _REST.match(text, m.end()).end()
        if end < n and text[end] == '"':
            raise csv.Error("unterminated quoted field")
        yield cid, i, end
        i = end


def _parse(raw: str) -> list[str]:
    rows = list(csv.reader([raw]))
    if len(rows) != 1:
        raise csv.Error("a record did not parse as exactly one row")
    return rows[0]


def load_rows(path: Path, keep: set[str], protected: set[str]) -> pd.DataFrame:
    """Canonical rows whose comment_id is in `keep`, as a validated comment_id,text,language,sentiment frame.

    The file is decoded into one buffer (unavoidable: protected rows share the file). Records are then found by
    index scanning; for each, only the comment_id is extracted. A protected record is skipped by moving the index
    past it: its text and label are never extracted as field values, stored, converted, validated, hashed or
    returned. Only kept records are handed to csv.reader. Refuses an ID in neither set, a duplicate ID, and any
    kept or protected ID that is absent.
    """
    cr.load()  # refuse before reading
    cr.require_clean(keep | protected)
    rows, seen = [], set()
    try:
        with Path(path).open(encoding="utf-8-sig", newline="") as f:
            text = f.read()
        records = _records(text)
        first = next(records, None)
        if first is None or _parse(text[first[1]:first[2]]) != REQUIRED_COLUMNS:
            raise DatasetReadError(f"{path}: header is not {','.join(REQUIRED_COLUMNS)}")
        for cid, start, end in records:
            if cid in seen:
                raise SplitMembershipError(f"duplicate comment_id in {path}")
            seen.add(cid)
            if cid in protected:
                continue  # protected: nothing beyond the ID is extracted
            if cid not in keep:
                raise SplitMembershipError(f"{path} holds a record that is in no part of the split")
            row = _parse(text[start:end])
            if len(row) != len(REQUIRED_COLUMNS) or row[0] != cid:
                raise DatasetReadError(f"Malformed CSV: a kept row has {len(row)} fields")
            rows.append(row)
    except UnicodeDecodeError as exc:
        raise DatasetReadError(f"File is not valid UTF-8 ({exc.reason}): {path}") from None
    except (csv.Error, OSError) as exc:
        raise DatasetReadError(f"Cannot read {path}: {exc}") from None
    del text  # drop the raw buffer before anything else runs
    if seen != keep | protected:
        raise SplitMembershipError(f"{len((keep | protected) - seen)} split member(s) missing from {path}")
    df = pd.DataFrame(rows, columns=REQUIRED_COLUMNS, dtype=str)
    if errors := validate(df)[0]:
        raise SplitMembershipError(f"kept records failed validation: {len(errors)} error(s)")
    return cr.require_frame(df)


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Frozen split membership (IDs and hashes only).")
    parser.add_argument("mode", choices=["derive", "verify"])
    parser.add_argument("file", type=Path, nargs="?", help="verify: the artifact")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--eval-set", type=Path)
    parser.add_argument("--canonical", type=Path)
    parser.add_argument("--id")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.mode == "derive":
            if not all((args.dataset, args.eval_set, args.canonical, args.id, args.out)) or args.file:
                parser.error("derive needs --dataset, --eval-set, --canonical, --id and --out")
            r = derive(args.dataset, args.eval_set, args.canonical, args.id)
            dm.write_json_once(r, args.out)  # under data/ only; never overwrites
            os.chmod(args.out, stat.S_IREAD)  # read-only: immutable once written
        else:
            if not args.file:
                parser.error("verify needs the artifact path")
            r = load(args.file)
            if problems := pinned_problems(r):
                raise SplitMembershipError("; ".join(problems))
        path = args.out or args.file
        print(f"{args.mode.upper()} OK: {r['artifact_id']} counts {r['counts']} "
              f"content_sha256 {r['integrity']['content_sha256']} file_sha256 {dm.file_sha256(path)}")
    except DatasetReadError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    except (SplitMembershipError, ValueError, OSError, KeyError) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
