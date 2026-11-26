"""Stage a fresh English Twitter/X batch as PENDING records in a new folder. Imports nothing.

Usage:
    python scripts/prepare_x_fresh_batch.py SOURCE.csv REFERENCE.csv [REFERENCE.csv ...] OUTDIR [--prefix TWX622]

SOURCE columns: #, Sentiment, Comment (original text) or Comment, Posted by,
Date (M/D/YYYY [H:MM[:SS]] or YYYY-MM-DD; the post date, never an annotation date), Link.
REFERENCE: annotation working files, oldest first. Include pre-redaction copies (e.g. an earlier batch's
*_batch_pending.csv) so redacted records still match. Any source row whose text matches a reference
record (case, spacing and Unicode normalised) is excluded; the matched record's state comes from the
LAST reference holding that comment_id, and its label stands (the source label never overrides it).
Rows merely similar (difflib ratio >= NEAR_DUP) to a reference record or to another new row are held
back in a separate pending file for human review, never staged as verified new.

Writes into OUTDIR, which must not exist and must be under data/ (nothing existing is changed).
<P> is --prefix (default TWX384):
  <P>_batch_pending.csv           annotation template columns; comment_id <P>-<source #>;
                                  language 'en' (assigned, not detected or confirmed);
                                  anonymized 'no'; review_status 'pending'; no annotator or label fields;
                                  source label kept only at the end of notes, marked unverified.
  <P>_source_metadata.csv         per record: source row, source label, the filename's verification
                                  claim, post date, language/privacy/near-duplicate flags, source file
                                  SHA-256. language_confirmed is always 'no'. No text, handles or links.
  <P>_exclusions.csv              excluded rows, the matched record and both labels. No text.
  <P>_near_duplicates_pending.csv held-back near-duplicates (only if any; same columns, pending, flagged).
  language_confirmation_<P>.csv   worksheet for staged records the English heuristic could not confirm.
  privacy_review_<P>.csv          blank privacy worksheet in privacy_review.py's format (staged rows).
Posted by and Link are dropped (the source file keeps them). Prints counts and IDs only.
A source holding any consumed record is refused whole, before any exclusion.
Exit codes: 0 = staged, 1 = refused, 2 = an input could not be read.
"""

from __future__ import annotations

import argparse
import csv
import difflib
import hashlib
import io
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.services.annotation import ANNOTATION_COLUMNS, PENDING, normalise_for_duplicates  # noqa: E402
from scripts import consumed_registry as cr  # noqa: E402
from scripts.export_annotations import location_problem, publish_csv  # noqa: E402
from scripts.import_twitter_batch import workflow_problems  # noqa: E402
from scripts.privacy_review import SHEET_COLUMNS  # noqa: E402

ID_COL, LABEL_COL, DATE_COL = "#", "Sentiment", "Date"
TEXT_COLS = ("Comment (original text)", "Comment")  # the first one present is the text column
SOURCE_COLUMNS = [ID_COL, LABEL_COL, TEXT_COLS[0], "Posted by", DATE_COL, "Link"]
LABELS = {"positive", "negative", "neutral", "mixed"}
DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d")
NEAR_DUP = 0.8  # shortcut: difflib ratio on normalised text, O(rows x refs); use MinHash past ~20k references
PROVENANCE = {"source_category": "Twitter/X", "collection_method": "user-provided CSV import",
              "anonymized": "no"}
META_COLUMNS = ["comment_id", "source_row", "source_sentiment", "source_verification_claim",
                "source_post_date", "language_assigned", "language_check", "language_confirmed",
                "privacy_flags", "near_duplicate_of", "staging", "source_file_sha256"]
EXCL_COLUMNS = ["source_row", "source_sentiment", "matched_comment_id", "matched_reference", "matched_language",
                "matched_review_status", "matched_adjudicated_label", "labels_agree", "decision"]
LANG_SHEET = ["comment_id", "source_row", "assigned_language", "text", "confirmed_language", "review_notes"]
PRIVACY = {"mention": r"(?<!\w)@\w", "url": r"https?://|www\.", "email": r"\S+@\S+\.\w+",
           "long_digits": r"\d[\d\s-]{6,}\d"}
EN_WORDS = set("the a an and or but is are was were be been i you he she it we they this that to of in on for "
               "with my your not no so just do does did have has had at as by from what who how why if all can "
               "will would me him her them our its it's i'm don't".split())


def english_check(text: str) -> str:
    """shortcut: script share + English function-word rate, not a language detector; a person confirms 'check'."""
    letters = [c for c in text if c.isalpha()]
    latin = sum(unicodedata.name(c, "").startswith("LATIN") for c in letters) / len(letters) if letters else 0
    words = re.findall(r"[a-z']+", text.lower())
    if latin < 0.8 or (len(words) >= 4 and sum(w in EN_WORDS for w in words) / len(words) < 0.15):
        return "check"
    return "likely_en"


def read_csv(path: Path, data: bytes | None = None) -> list[dict]:
    data = path.read_bytes() if data is None else data
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True))


def parse_post_date(value: str) -> str | None:
    head = value.strip().split()[0] if value.strip() else ""
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(head, fmt).date().isoformat()
        except ValueError:
            pass
    return None


def similarity(a: str, b: str) -> float:
    """difflib ratio when it can reach NEAR_DUP, else 0 (the cheap bounds skip most pairs)."""
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.real_quick_ratio() >= NEAR_DUP and m.quick_ratio() >= NEAR_DUP else 0.0


def stage(source: Path, references: list[Path], prefix: str = "TWX384") -> tuple[dict[str, list[dict]], list[str]]:
    cr.load()  # refuse before any file is read
    raw = source.read_bytes()
    rows, errors = read_csv(source, raw), []
    text_col = next((c for c in TEXT_COLS if c in (rows[0] if rows else {})), TEXT_COLS[0])
    if missing := [c for c in (ID_COL, LABEL_COL, text_col, "Posted by", DATE_COL, "Link")
                   if c not in (rows[0] if rows else {})]:
        return {}, [f"missing source column(s): {missing}"]
    latest, ref_norm = {}, {}  # comment_id -> newest record; normalised text -> (comment_id, reference name)
    for path in references:
        ref = read_csv(path)
        if missing := [c for c in ("comment_id", "text", "language", "review_status", "adjudicated_label")
                       if c not in (ref[0] if ref else {})]:
            return {}, [f"reference {path.name} is not an annotation working file (missing {missing})"]
        for r, norm in zip(ref, normalise_for_duplicates(pd.Series([x["text"] for x in ref], dtype=str))):
            latest[r["comment_id"]] = r
            ref_norm.setdefault(norm, (r["comment_id"], path.name))
    src_norm = normalise_for_duplicates(pd.Series([r[text_col] for r in rows], dtype=str))
    claim = m.group(1) if (m := re.search(r"\((\d+ verified[^)]*)\)", source.name)) else ""
    tag = f"x_fresh_{prefix.removeprefix('TWX')}"
    sha = hashlib.sha256(raw).hexdigest()
    # Every source row, before any duplicate exclusion. References are screens only: they are never staged.
    checkable = [r for r in rows if None not in r and None not in r.values() and r[text_col].strip()]
    numbers = [r[ID_COL].strip() for r in checkable]
    cr.require_clean([f"{prefix}-{int(n):03d}" for n in numbers if n.isascii() and n.isdigit()],
                     [r[text_col] for r in checkable])
    out: dict[str, list[dict]] = {"batch": [], "held": [], "meta": [], "excl": [], "lang": [], "privacy": []}
    seen, cands = set(), []
    for i, (r, norm) in enumerate(zip(rows, src_norm), start=2):
        if None in r or None in r.values():
            errors.append(f"line {i}: wrong field count"); continue
        n, label, text = r[ID_COL].strip(), r[LABEL_COL].strip().casefold(), r[text_col]
        if not (n.isascii() and n.isdigit() and int(n) >= 1) or n in seen:
            errors.append(f"line {i}: '#' must be a unique positive whole number"); continue
        seen.add(n)
        if (posted := parse_post_date(r[DATE_COL])) is None:
            errors.append(f"line {i} (#{n}): Date is not M/D/YYYY or YYYY-MM-DD"); continue
        if label not in LABELS or not text.strip():
            errors.append(f"line {i} (#{n}): invalid sentiment or empty text"); continue
        if hit := ref_norm.get(norm):
            match = latest[hit[0]]
            out["excl"].append({
                "source_row": n, "source_sentiment": label, "matched_comment_id": match["comment_id"],
                "matched_reference": hit[1], "matched_language": match["language"],
                "matched_review_status": match["review_status"],
                "matched_adjudicated_label": match["adjudicated_label"],
                "labels_agree": "yes" if match["adjudicated_label"] == label else "no",
                "decision": "excluded: duplicate of existing record; existing adjudicated label stands"})
            continue
        cid = f"{prefix}-{int(n):03d}"
        if cid in latest:
            errors.append(f"line {i} (#{n}): {cid} already exists in a reference; use another --prefix"); continue
        cands.append((n, label, text, norm, posted, cid))

    # Near-duplicate screen: against every reference text and between the new rows themselves.
    near: dict[str, list[str]] = {c[5]: [] for c in cands}
    for k, (_, _, _, norm, _, cid) in enumerate(cands):
        near[cid] += [f"{rc} ({s:.3f})" for rn, (rc, _) in ref_norm.items() if (s := similarity(norm, rn)) >= NEAR_DUP]
        for _, _, _, norm2, _, cid2 in cands[k + 1:]:
            if (s := similarity(norm, norm2)) >= NEAR_DUP:
                near[cid].append(f"{cid2} ({s:.3f})")
                near[cid2].append(f"{cid} ({s:.3f})")

    for n, label, text, _, posted, cid in cands:
        lang_check, held = english_check(text), bool(near[cid])
        flags = [k for k, p in PRIVACY.items() if re.search(p, text)]
        out["held" if held else "batch"].append({
            **dict.fromkeys(ANNOTATION_COLUMNS, ""), **PROVENANCE, "comment_id": cid, "text": text,
            "language": "en", "collection_date": posted, "source_reference": f"{tag} source #{n}",
            "review_status": PENDING,
            "notes": f"source #{n}; language 'en' assigned at import, not confirmed"
                     f"{' (needs human confirmation)' if lang_check == 'check' else ''}; "
                     + (f"possible near-duplicate of {', '.join(near[cid])}: held for human review, not "
                        f"verified new; " if held else "")
                     + f"source claim '{claim}' is source metadata, not a Centi review; "
                     f"source-provided sentiment (unverified, not an annotation): {label}"})
        out["meta"].append({"comment_id": cid, "source_row": n, "source_sentiment": label,
                            "source_verification_claim": claim, "source_post_date": posted,
                            "language_assigned": "en", "language_check": lang_check, "language_confirmed": "no",
                            "privacy_flags": ";".join(flags), "near_duplicate_of": ";".join(near[cid]),
                            "staging": "held_near_duplicate" if held else "staged", "source_file_sha256": sha})
        if held:
            continue
        out["privacy"].append({"comment_id": cid, "language": "en", "original_text": text,
                               **dict.fromkeys(SHEET_COLUMNS[3:], "")})
        if lang_check == "check":
            out["lang"].append({"comment_id": cid, "source_row": n, "assigned_language": "en", "text": text,
                                "confirmed_language": "", "review_notes": ""})
    return out, errors


def write_new(path: Path, rows: list[dict], columns: list[str]) -> None:
    with open(path, "x", encoding="utf-8-sig", newline="") as f:  # 'x': never overwrite
        w = csv.DictWriter(f, fieldnames=columns)
        w.writeheader()
        w.writerows(rows)


@cr.guarded_cli
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    p = argparse.ArgumentParser(description="Stage the fresh X batch as pending records (no import).")
    p.add_argument("source", type=Path)
    p.add_argument("references", type=Path, nargs="+", help="reference working files, oldest first")
    p.add_argument("outdir", type=Path)
    p.add_argument("--prefix", default="TWX384", help="comment_id prefix: TWX followed by digits")
    a = p.parse_args(argv)
    if not re.fullmatch(r"TWX\d+", a.prefix):
        print("ERROR: --prefix must be TWX followed by digits", file=sys.stderr)
        return 1
    if a.outdir.exists() or (problem := location_problem(a.outdir / "x.csv")):
        print(f"ERROR: {'output folder already exists' if a.outdir.exists() else problem}", file=sys.stderr)
        return 1
    try:
        out, errors = stage(a.source, a.references, a.prefix)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        print(f"ERROR: cannot read input: {type(exc).__name__}", file=sys.stderr)
        return 2
    batch = pd.DataFrame(out.get("batch", []), columns=ANNOTATION_COLUMNS, dtype=str)
    held = pd.DataFrame(out.get("held", []), columns=ANNOTATION_COLUMNS, dtype=str)
    if not errors:
        errors = workflow_problems(batch) if len(batch) else ["no records left to stage"]
        errors += workflow_problems(held) if len(held) else []
    if errors:
        print(f"ERROR: nothing written ({len(errors)} problem(s)):", *errors, sep="\n  - ", file=sys.stderr)
        return 1

    for frame in (batch, held):  # again, just before writing
        cr.require_frame(frame)
    cr.require_unchanged(a.source, out["meta"][0]["source_file_sha256"], "source_changed")
    P = a.prefix
    a.outdir.mkdir(parents=True)
    write_new(a.outdir / f"{P}_source_metadata.csv", out["meta"], META_COLUMNS)
    write_new(a.outdir / f"{P}_exclusions.csv", out["excl"], EXCL_COLUMNS)
    write_new(a.outdir / f"language_confirmation_{P}.csv", out["lang"], LANG_SHEET)
    write_new(a.outdir / f"privacy_review_{P}.csv", out["privacy"], SHEET_COLUMNS)
    if len(held):
        publish_csv(held, a.outdir / f"{P}_near_duplicates_pending.csv", check=workflow_problems)
    publish_csv(batch, a.outdir / f"{P}_batch_pending.csv", check=workflow_problems)

    meta = pd.DataFrame(out["meta"])
    flags = Counter(f for x in meta["privacy_flags"] for f in x.split(";") if f)
    print(f"Source rows: {len(meta) + len(out['excl'])} | excluded duplicates: {len(out['excl'])} "
          f"| staged: {len(batch)} | held near-duplicates: {len(held)} {list(held['comment_id'])}")
    by_ref = Counter(e["matched_reference"] for e in out["excl"])
    print("Exclusions by first matching reference:", dict(by_ref))
    for e in out["excl"]:
        print(f"  excluded #{e['source_row']} -> {e['matched_comment_id']} ({e['matched_review_status']}); "
              f"source {e['source_sentiment']} vs existing {e['matched_adjudicated_label']}")
    staged = meta[meta["staging"] == "staged"]
    print("Staged source labels (unverified):", dict(Counter(staged["source_sentiment"])))
    print("Language heuristic (none confirmed):", dict(Counter(meta["language_check"])),
          "| confirmation needed:", list(meta.loc[meta["language_check"] == "check", "comment_id"]))
    print("Privacy flags (records):", dict(flags), "| any flag:", int((meta["privacy_flags"] != "").sum()))
    print(f"review_status: "
          f"{dict(Counter(batch['review_status']))} | anonymized: {dict(Counter(batch['anonymized']))}")
    print(f"Written to {a.outdir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
