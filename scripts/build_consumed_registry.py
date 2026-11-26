"""Phase 2 builder for the consumed-record registry. LOCAL ONLY: the owner runs it once, outside any AI session.

Reads only the comment_id and text columns of each consumed source (and only original_text_sha256 of each
owner-approved redaction log in REDACTION_LOGS). Never reads labels, split files or eval_set.csv. Writes one new
consumed_registry_v<N>.json whose bytes are consumed_registry.canonical_bytes() and which the guard's own
parser accepts, plus its companion build record docs/provenance/consumed_registry_v<N>.build.json (written first;
counts, repository-relative paths and file hashes only). Never overwrites a file and never edits PINS. Prints counts,
the registry's sha256 and the companion's path only. Every input and output must be inside the repository.

    python scripts/build_consumed_registry.py --version 1 --date 2026-12-01 --decision consumed-registry-v1 \\
        --source B1 data/datasets/centi_v1_en_canonical_01.csv 1094 recorded:<sha256> \\
        --source B3 data/annotations/working/review_23_privacy_followup.csv unknown recorded:<sha256> \\
        --source I01 data/annotations/working/review_01_transferred.csv 260 session:<sha256> \\
        [--source ... for every one of the 46 SOURCES] --output data/consumed/consumed_registry_v1.json

Every --source must repeat its SOURCES entry exactly: inventory ID, path, expected count (or "unknown") and the
labelled hash. All 46 are required. Redaction logs are not arguments: REDACTION_LOGS is the only selection.

Reproducibility rebuild (Phase 2 step 5): the same command with --output naming a new registry path and
--companion-output a new companion path, both inside the repository, fresh, and in folders that already exist. The
paths are never written into the registry, so identical inputs give identical registry bytes:

    ... --output data/consumed/rebuild/consumed_registry_v1.json \\
        --companion-output data/consumed/rebuild/consumed_registry_v1.build.json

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
# The ONLY consumed sources, all required: (inventory ID, path relative to ROOT, expected records or None for
# unknown, hash kind, sha256). Generated from docs/decisions/consumed_registry_inventory_record.md §3.1-3.2 at
# 6db3156 under owner decisions A-D and 6a-6c (consumed_registry.md, "Source table"): B6 (eval_set.csv) excluded,
# covered through B1. "recorded" = earlier recorded baseline; "session" = session-only metadata hash, never a
# historical baseline. Change only by owner-approved, reviewed commit.
SOURCES: tuple[tuple[str, str, int | None, str, str], ...] = (
    ("B1", "data/datasets/centi_v1_en_canonical_01.csv", 1094, "recorded",
     "3d6dbf96f770bb148ceac590dd15b0858b41836eb072e003e333b6b6eeb34205"),
    ("B2", "data/annotations/working/v1_en_merged_01.csv", 1264, "recorded",
     "aba1de5e1108022e913fc4c62a0b9b061b3fb7b0d0b20c53147176c1db0e6710"),
    ("B3", "data/annotations/working/review_23_privacy_followup.csv", None, "recorded",
     "96217aaa729e5564ce2dddcb36ff06176444f2b2c9b3e3edc9ae0dd0b021bc99"),
    ("B4", "data/annotations/working/twx384_08_approved.csv", None, "recorded",
     "d0fcecacdbddaf88e17774057536b20597b631b73562353e875e0469c73a3941"),
    ("B5", "data/annotations/working/twx627_09_approved.csv", None, "recorded",
     "f7a7755eb8aa7f492cc404acca613ca515e5b0d1e025c8940271b319bf7f9f7c"),
    ("B7", "data/annotations/working/review_22_en_approved.csv", None, "recorded",
     "f59b01d8214bd6b10d19d8449b583b7b362543f6353b012c819635d01c5a3b73"),
    ("B8", "data/annotations/working/review_01_duplicates_resolved.csv", 260, "recorded",
     "5894df8bce658398772fe0f92bc37a0c66c57da3bdcc8f063cd203ed77907285"),
    ("B9", "data/annotations/twitter_x_196_batch.csv", None, "recorded",
     "9d551d36453e84eb6da50894f56cec00c184d137a1baacae3fcb05c42bc94a77"),
    ("B10", "data/datasets/twitter_x_reviews_pilot.csv", 64, "recorded",
     "3886445d0049cf76d1f48dc21a2657a20f2647aa1ee75afb2f6ba4a042c0ed0d"),
    ("C1", "data/annotations/working/review_08_permission_pending.csv", 260, "recorded",
     "778ad63cd71cd5602c5f512d2d4c3f6c7f4a24628692cd45ce2f5b634ce99804"),
    ("C2", "data/annotations/working/review_20_adjudicated.csv", 260, "recorded",
     "68b32fa7acd97322f17058243e8881377e53b80d0c99ffb2da1ae313bbb3de72"),
    ("C3", "data/annotations/working/review_21_en_owner_risk.csv", 260, "recorded",
     "28cc2ab0109bea699d61f7bc3b0be155b4cdd279e0ef869ff91195d34f185d38"),
    ("C4", "data/imports/x_fresh_384/TWX384_batch_pending.csv", None, "recorded",
     "18d894eb332d6ec061e451333bb7c044d65d706d2b52d764afc955d9850ad1d1"),
    ("C5", "data/annotations/working/twx627_00_group2_pending.csv", None, "recorded",
     "8462bfa291069f104dfea461ca1816b2fd6dd37244d7cc050494ddc9becbb443"),
    ("I01", "data/annotations/working/review_01_transferred.csv", 260, "session",
     "df4237cd638b61006d4a092417aae7b552cfe2ff38e4857f9928624c2f6d18c7"),
    ("I02", "data/annotations/working/review_03_privacy.csv", 260, "session",
     "b90207635a37e3034f9ff7504d54742457c7e7a5b5d63219e79e828d05a5183b"),
    ("I03", "data/annotations/working/review_04_second_review.csv", 260, "session",
     "2baf49519cc846dfe0ea728b530917ae98c37c39f311b9f99716a76f6cdb52e8"),
    ("I04", "data/annotations/working/review_05_adjudicated.csv", 260, "session",
     "5c236117548049c4dac99e25c2f8a09df9b8fe4342c8c65e8a360cb4b14b2eda"),
    ("I05", "data/annotations/working/review_06_privacy_pilot.csv", 260, "session",
     "4ef13dfc1b641b0fd8f617f92751a69690594cd6114b1b671209981a16a3c074"),
    ("I06", "data/annotations/working/review_07_provenance_pilot.csv", 260, "session",
     "8add7ac40c4e1b52d5fdb66b5e56cc68b1dbdc235e12ebcf80242b68cd9a25f3"),
    ("I07", "data/annotations/working/review_09_adjudicated.csv", 260, "session",
     "72c095e21ca4c7b72036a93d40a96b82318f449f852bc02250d673ae305bc125"),
    ("I08", "data/annotations/working/review_10_adjudicated.csv", 260, "session",
     "e89552b61b6113f433dae346da7b2fe5565572c882e31eda8c6d217efdf65f21"),
    ("I09", "data/annotations/working/review_11_adjudicated.csv", 260, "session",
     "516a93f777ae3a51d76e1869d3428a026565ae36588181ff27cde5cbc8cb40b5"),
    ("I10", "data/annotations/working/review_12_adjudicated.csv", 260, "session",
     "48f4a95a0e17371a9cc3e77e8559e9376fc49e4f8f2e76c92e9a3a2dd1c6d486"),
    ("I11", "data/annotations/working/review_13_adjudicated.csv", 260, "session",
     "10772ececfd2246e5657b6bb6d2a20799d565777609b203e5320e0a08ee22aa8"),
    ("I12", "data/annotations/working/review_14_adjudicated.csv", 260, "session",
     "0fe3dfac8ed0d341923729114ad5e6c4cd162334ee53ad4f48a91ff30c52d8dd"),
    ("I13", "data/annotations/working/review_15_adjudicated.csv", 260, "session",
     "9d324314f179c2d5560e7ecc8ec224146c34a84370e287cc317b8178da370432"),
    ("B12", "data/annotations/working/review_16_independent_verified.csv", None, "recorded",
     "99d28610391fb6cc0d7b4a6061a64963cfb80f36336898af9cd0769cf6a35e21"),
    ("I14", "data/annotations/working/review_17_second_review_en.csv", 260, "session",
     "b3e86ad4aa611ae893a7b6372453f115edf4c252b2e44585d82f3fcf8700a227"),
    ("I15", "data/annotations/working/review_18_adjudicated.csv", 260, "session",
     "7954b77b9f8cc043c6ee9420959b472556b69b3787448288f001eaef29c290fa"),
    ("I16", "data/annotations/working/review_19_adjudicated_excel_export.csv", 260, "session",
     "597a7f2ca079290f9a7840685b1243769f99d50be8f049d0f0d1bbfbcc0da497"),
    ("I17", "data/annotations/working/twx384_01_first_review.csv", 377, "session",
     "8efa0cbbeb4cb124ec8371a28d44128156adad489d1aba636637675bd4b57eff"),
    ("I18", "data/annotations/working/twx384_02_privacy.csv", 377, "session",
     "9c6bd5cf35265708a5878374e64ae5bfc787fb87195f0bfd6e69b72b3a7a585d"),
    ("I19", "data/annotations/working/twx384_03_second_r01.csv", 377, "session",
     "ee176cf6e19304637c044e5d3b9521517356dc4698451a653d3236a30f2bec43"),
    ("I20", "data/annotations/working/twx384_04_adjudicated.csv", 377, "session",
     "a0eebc8d1ad2b9620b753f940b9edf858871f53c92e5adfe22cd9728c1ecf9bc"),
    ("I21", "data/annotations/working/twx384_05_owner_resolved.csv", 377, "session",
     "d596b339d8d8b3df6bdfcf437e56168bf76e165ff8f58d7fd1588df392edc843"),
    ("I22", "data/annotations/working/twx384_06_owner_risk_registered.csv", 377, "session",
     "67f5cbdd2ef6d1f831370b70e95899e90b060db066cc2136b9f60e0f624a8dda"),
    ("I23", "data/annotations/working/twx384_07_privacy_followup.csv", 377, "recorded",
     "50d48a07dd34fc18c645f34c37b064feda1cd6ad7b9d531f0af48e56618a826a"),
    ("I24", "data/annotations/working/twx627_01_privacy_applied.csv", 627, "session",
     "2ab9f04a9ebb45dc44cbfa07c1194fdfd71678e363571ca5ff9334840a6197c9"),
    ("I25", "data/annotations/working/twx627_02_first_review_transferred.csv", 627, "session",
     "d73c95b97651bf54dac6d0f8d8fa409ce8b12617ba6355ed1b977a072d8e7797"),
    ("I26", "data/annotations/working/twx627_03_second_review_transferred.csv", 627, "session",
     "e75780c8b70704c7e701273a8b3e1e8d208208fe58d46d15cbfa14e967c9779b"),
    ("N3", "data/annotations/working/twx627_04_adjudicated.csv", 627, "recorded",
     "071dad348655eca1eeafc39065483a58f6f1ab06a414299095dc6add30434078"),
    ("I27", "data/annotations/working/twx627_05_agreements_adjudicated.csv", 627, "session",
     "56980a906f497f258e329c8f5c7d8b2625582d58e4f61442a7df9264b4c4908b"),
    ("I28", "data/annotations/working/twx627_06_uncertainty_resolved.csv", 627, "recorded",
     "5b2dfbc85026e05e719de125aa8f6a47719d4a44fd91275976b31444bd18e451"),
    ("I29", "data/annotations/working/twx627_07_owner_risk_registered.csv", 627, "recorded",
     "c6574167fde83da069a0f8759ff782a9a3b2bfe6bcbf91845c2f1bc7f1da15db"),
    ("I30", "data/annotations/working/twx627_08_owner_risk_complete.csv", 627, "recorded",
     "b112e29d16175140ab6ead571d568531b2deeebe7072881a8e51b284777c3a68"),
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


def destinations(version: int, output, companion_output=None) -> tuple[Path, Path]:
    """(registry, companion) to write. Without companion_output: outputs(version), and output must name that registry.
    With it (reproducibility rebuild, step 5): any two different paths inside the repository. Never in the registry."""
    registry, record = outputs(version)
    if companion_output is None:
        if _rel(output) != _rel(registry):
            raise BuildError(f"output must be {_rel(registry)}, or give --companion-output for a reproducibility build")
        return registry, record
    registry, record = ROOT / _rel(output), ROOT / _rel(companion_output)
    if _rel(registry).casefold() == _rel(record).casefold():  # casefold: one file on Windows
        raise BuildError("the registry and companion outputs are the same file")
    return registry, record


def _check_name(path: Path) -> None:
    name = path.name.casefold()
    if name == "eval_set.csv" or "split" in name or path.suffix.casefold() != ".csv":
        raise BuildError("input is eval_set.csv, a split file or not a .csv file")


def _read(path: Path, columns: list[str], label: str, expected_sha: str | None = None,
          hash_kind: str = "recorded hash") -> tuple[pd.DataFrame, str]:
    """(only these columns, sha256 of the file), parsed from the bytes that were hashed and, if given, checked."""
    path = Path(path)
    _check_name(path)
    try:
        data = path.read_bytes()
    except OSError:
        raise BuildError(f"{label}: cannot read file") from None
    if expected_sha is not None and cr.sha256(data) != expected_sha.lower():  # before any parsing
        raise BuildError(f"{label}: sha256 differs from the {hash_kind}")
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


HASH_KINDS = {"recorded": "recorded hash", "session": "session-only hash"}  # kind -> wording in a refusal


def _approved_sources() -> dict[str, tuple[str, int | None, str, str]]:
    """SOURCES checked before any file is read: {ID: (path, expected records or None, hash kind, sha256)}."""
    table = SOURCES
    if type(table) is not tuple or not table or not all(type(s) is tuple and len(s) == 5 for s in table):
        raise BuildError("the approved source table is invalid")
    for i, p, expected, kind, h in table:
        if not (cr._SLUG.fullmatch(i if type(i) is str else "") and type(p) is str and p
                and (expected is None or (type(expected) is int and expected >= 1)) and kind in HASH_KINDS
                and cr._is_hash(h) and _rel(ROOT / p) == p):  # recorded as written, so it must be exact
            raise BuildError("the approved source table is invalid")
        try:
            _check_name(Path(p))  # never eval_set.csv (B6, decision B) or a split file
        except BuildError:
            raise BuildError("the approved source table lists eval_set.csv, a split file or a non-.csv file") from None
    for column in ([s[0] for s in table], [str((ROOT / s[1]).resolve()).casefold() for s in table],
                   [s[4] for s in table]):
        if len(set(column)) != len(column):
            raise BuildError("the approved source table repeats an ID, path or hash")
    return {i: (p, expected, kind, h) for i, p, expected, kind, h in table}


def _check_sources(sources, approved) -> None:
    """Every --source repeats its SOURCES entry exactly, and all of them are given. Before any file is read."""
    names = {s[0] for s in sources}  # build() has already refused a repeated ID
    if missing := sorted(set(approved) - names):
        raise BuildError(f"sources missing from the approved table: {', '.join(missing)}")
    if unexpected := sorted(names - set(approved)):
        raise BuildError(f"sources not in the approved table: {', '.join(unexpected)}")
    for name, path, expected, kind, sha in sources:
        p, approved_expected, approved_kind, approved_sha = approved[name]
        if _rel(path) != p:
            raise BuildError(f"{name}: path differs from the approved source table")
        if expected != approved_expected:
            raise BuildError(f"{name}: expected count differs from the approved source table")
        if kind != approved_kind or type(sha) is not str or sha.lower() != approved_sha:
            raise BuildError(f"{name}: hash label or value differs from the approved source table")


def build(sources, version: int, created: str, decision: str) -> tuple[bytes, dict]:
    """sources: (inventory ID, path, expected records or None for unknown, hash kind, sha256), exactly the SOURCES
    table. Returns (registry file bytes, evidence).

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
    table = _approved_sources()
    _check_sources(sources, table)
    rels = [_rel(s[1]) for s in sources]  # before any file is read

    listed, ids, texts, hashes, used, read_logs = [], set(), [], set(), [], []
    for (name, path, expected, kind, _), rel in zip(sources, rels):
        expected_sha = table[name][3]  # equal to the given one (checked above), in the table's lowercase form
        df, sha = _read(path, COLUMNS, name, expected_sha, HASH_KINDS[kind])
        if df.empty:  # an unknown expected count never stands in for zero
            raise BuildError(f"{name}: has no records")
        if expected is not None and len(df) != expected:
            raise BuildError(f"{name}: record count differs from the expected count")
        stable = [cr.stable_id(i) for i in df["comment_id"]]
        if not all(stable) or not all(cr._ID.fullmatch(i) for i in stable):
            raise BuildError(f"{name}: a record has an empty or invalid comment_id")
        keys = cr.match_text(df["text"])
        if not all(keys):
            raise BuildError(f"{name}: a record has empty text")
        listed.append({"name": name, "sha256": sha, "records": len(df)})
        # records is observed; expected_records is the table's (None = unknown); hash_check says which kind of hash.
        used.append({"name": name, "path": rel, "sha256": sha, "records": len(df), "expected_records": expected,
                     "expected_sha256": expected_sha, "hash_check": kind})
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


def _command(version: int, created: str, decision: str, sources, output: str | None = None,
             companion_output: str | None = None) -> list[str]:
    command = ["--version", str(version), "--date", created, "--decision", decision]
    for s in sources:
        expected = "unknown" if s["expected_records"] is None else str(s["expected_records"])
        command += ["--source", s["name"], s["path"], expected, f"{s['hash_check']}:{s['expected_sha256']}"]
    command += ["--output", output or _rel(outputs(version)[0])]
    return command + (["--companion-output", companion_output] if companion_output else [])


def companion(raw: bytes, evidence: dict, version: int, created: str, decision: str, output=None,
              companion_output=None) -> bytes:
    """The committed build record: no text, label, ID or record hash. Its command uses repository-relative paths.
    output/companion_output as in destinations(); a reproducibility build records its own paths."""
    path, record = destinations(version, output or outputs(version)[0], companion_output)
    registry = _rel(path)
    return cr.canonical_bytes({
        "format": BUILD_FORMAT, "version": version, "created": {"date": created, "decision": decision},
        "registry": {"path": registry, "sha256": cr.sha256(raw), "counts": json.loads(raw)["counts"]},
        "hash_counts": evidence["hash_counts"], "sources": sorted(evidence["sources"], key=lambda s: s["name"]),
        "redaction_logs": evidence["redaction_logs"],
        "builder": {"path": BUILDER, "sha256": cr.sha256(Path(__file__).read_bytes())},
        "runtime": {"python": platform.python_version(), "pandas": pd.__version__},
        "command": _command(version, created, decision, evidence["sources"], registry,
                            None if companion_output is None else _rel(record))})


def write(raw: bytes, build_record: bytes, output: Path, version: int, companion_output=None) -> tuple[str, str]:
    """Companion first, then registry; neither is overwritten and no folder is created. Both destinations are checked
    before either is written. Returns (registry sha256, companion's repository-relative path)."""
    registry, record = destinations(version, output, companion_output)
    if registry.exists() or record.exists():
        raise BuildError("the registry or its companion already exists; neither is ever overwritten")
    if not registry.parent.is_dir() or not record.parent.is_dir():
        raise BuildError(f"{_rel(registry.parent)} or {_rel(record.parent)} does not exist; create it first")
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
_SOURCE = {"name", "path", "sha256", "records", "expected_records", "expected_sha256", "hash_check"}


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


# Approved historical builders (docs/decisions/consumed_registry.md, Step 5a): (full commit id, sha256 of BUILDER
# at that commit). Only these are trusted; history is never searched for a matching hash.
ACCEPTED_BUILDERS = (("4473f84bcde7c73b7766cf17136ed5b30db47f69",
                      "42ba2399cdc197c6220dcf7fba9fa52eb803c4653b464c52985d0599a2579a2d"),)


def _git(repo: str, *args: str) -> bytes | None:
    """stdout of a successful git command, or None on any failure (fail closed)."""
    try:
        p = subprocess.run(["git", "--no-replace-objects", "-C", repo, *args], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return p.stdout if p.returncode == 0 and type(p.stdout) is bytes else None


def _historical_builder(digest) -> bool:
    """digest is the BUILDER hash of an allowlisted commit that is an ancestor of HEAD, read from git's objects."""
    if not all(type(c) is str and len(c) == 40 and set(c) <= set("0123456789abcdef") and cr._is_hash(h)
               for c, h in ACCEPTED_BUILDERS):
        return False  # a malformed allowlist trusts nothing
    repo = str(Path(__file__).resolve().parents[1])
    for commit, expected in ACCEPTED_BUILDERS:
        if digest != expected:
            continue
        resolved = _git(repo, "rev-parse", "--verify", "--end-of-options", commit + "^{commit}")
        if (resolved is None or resolved.strip() != commit.encode()
                or _git(repo, "merge-base", "--is-ancestor", "--end-of-options", commit, "HEAD") is None):
            return False
        blob = _git(repo, "cat-file", "blob", "--end-of-options", f"{commit}:{BUILDER}")
        return blob is not None and cr.sha256(blob) == expected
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
                      and cr._is_hash(s["sha256"]) and type(s["records"]) is int for s in c["sources"]))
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
    approved = _approved_sources()
    if sorted(by_name) != sorted(approved) or any(
            (s["path"], s["expected_records"], s["hash_check"], s["expected_sha256"]) != approved[s["name"]]
            or s["expected_sha256"] != s["sha256"]
            or (s["expected_records"] is not None and s["expected_records"] != s["records"])
            for s in c["sources"]):
        raise BuildError("the companion's sources differ from the approved source table")
    built_by = c["builder"]
    if built_by["path"] != BUILDER or (built_by["sha256"] != cr.sha256(Path(__file__).read_bytes())
                                       and not _historical_builder(built_by["sha256"])):
        raise BuildError("the builder hash differs from the current builder and every verified approved builder")
    if not _builder_committed():  # always checked: a historical match never bypasses it
        raise BuildError(f"{BUILDER} is untracked or has uncommitted changes, or git is unavailable")
    if not all(type(v) is str and v for v in c["runtime"].values()):
        raise BuildError("the recorded runtime versions are empty")
    return digest


def _source(values: list[str]):
    if len(values) != 4:
        raise BuildError("--source takes ID PATH RECORDS KIND:SHA256")
    if values[2] == "unknown":
        records = None
    elif values[2].isascii() and values[2].isdigit() and int(values[2]) >= 1:
        records = int(values[2])
    else:
        raise BuildError("--source RECORDS must be a positive integer or 'unknown'")
    kind, _, sha = values[3].partition(":")
    if kind not in HASH_KINDS or not cr._is_hash(sha.lower()):  # an unlabelled hash is refused (decision 6a)
        raise BuildError("--source hash must be 'recorded:' or 'session:' followed by 64 hex characters")
    return values[0], Path(values[1]), records, kind, sha.lower()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", action="append", nargs="+", metavar="ARG",
                        help="ID PATH RECORDS|unknown recorded:SHA256|session:SHA256; one for each of the "
                             "46 SOURCES")
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--date", help="YYYY-MM-DD")
    parser.add_argument("--decision", help="short decision name without spaces")
    parser.add_argument("--output", type=Path, help="new data/consumed/consumed_registry_v<N>.json, or with "
                                                    "--companion-output any new registry path in the repository")
    parser.add_argument("--companion-output", type=Path,
                        help="reproducibility rebuild (step 5) only: a new companion path in the repository")
    parser.add_argument("--verify", action="store_true", help="read-only check before pinning; only with --version")
    args = parser.parse_args(argv)
    build_args = {"--source": args.source, "--date": args.date, "--decision": args.decision, "--output": args.output}
    if args.verify:
        if args.companion_output is not None or any(v is not None for v in build_args.values()):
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
        digest, record = write(raw, companion(raw, evidence, args.version, args.date, args.decision, args.output,
                                              args.companion_output), args.output, args.version, args.companion_output)
    except BuildError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    counts = json.loads(raw)["counts"]
    print(f"sources: {len(args.source)}; records: {counts['records']}; ids: {counts['ids']}; "
          f"text_sha256: {counts['text_sha256']}; match_sha256: {counts['match_sha256']}")
    print("text_sha256 from source text: {from_source_text}; from redaction logs: {from_redaction_logs}; "
          "in both: {in_both}; registry: {registry_text_sha256}".format(**evidence["hash_counts"]))
    print(f"registry file sha256: {digest}")
    if args.companion_output is None:
        print(f"companion build record: {record} (commit it; the registry stays local)")
    else:
        print(f"reproducibility companion: {record}; compare the registry sha256 with the original's")
    print("PINS were not changed. Rebuild, confirm the hash, then add the pin by reviewed commit.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
