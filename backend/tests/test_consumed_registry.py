"""Consumed-record guard: pins, strict schema, the three match keys, every entry point and retired readers.

SYNTHETIC records in system temp folders only. The pins here exist only inside test contexts.
"""

import contextlib
import copy
import csv
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from backend.app.services.annotation import export_canonical
from backend.tests import registry_sandbox as box
from backend.tests.test_annotation import data_tempdir, frame, record
from scripts import adjudication, annotation_readiness, consumed_registry as cr, dataset_manifest as dm
from scripts import eval_pipeline as ep, eval_set as es, export_annotations, import_twitter_batch
from scripts import import_twitter_reviews, independent_review, prepare_x_fresh_batch, privacy_review
from scripts import progressive_release, review_worksheet, second_review, split_membership as sm
from scripts import v1_en_improvement, verify_backend_inference

with mock.patch.dict(os.environ):  # importing the XLM-R runner redirects HF and temp folders for the process
    from scripts import run_experiment_xlmr_470 as x470


def setUpModule():
    unittest.enterModuleContext(box.sandbox())


@contextlib.contextmanager
def no_reads():
    blocked = mock.Mock(side_effect=AssertionError("data access before refusal"))
    with (mock.patch("builtins.open", blocked), mock.patch("io.open", blocked), mock.patch("pandas.read_csv", blocked),
          mock.patch.multiple(Path, open=blocked, read_bytes=blocked, read_text=blocked, exists=blocked,
                              is_file=blocked, mkdir=blocked)):
        yield
    blocked.assert_not_called()


def run(main, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


class GuardCase(unittest.TestCase):
    def refuses(self, code, fn, *args):
        with self.assertRaises(cr.ConsumedGuardError) as caught:
            fn(*args)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(str(caught.exception), f"{code}: {cr.REASONS[code]}")  # fixed text: nothing from a record
        return caught.exception

    def file_refuses(self, code, change):
        r = copy.deepcopy(box.registry_record(ids=["syn-a"], texts=["Synthetic registry text."]))
        change(r)
        with box.pinned(cr.canonical_bytes(r)):
            self.refuses(code, cr.load)


class TrustTests(GuardCase):
    def test_empty_pins_refuse_before_reading(self):
        with box.inactive(), no_reads():
            self.refuses("trust_config_invalid", cr.load)
            self.refuses("trust_config_invalid", cr.require_clean)  # an empty input is not a pass either

    def test_invalid_pin_configuration(self):
        good = "a" * 64
        for pins in (None, [(1, good)], ((2, good),), ((True, good),), ((1, "xyz"),), ((1, good.upper()),),
                     ((1, good), (1, "b" * 64)), ((1, good), (3, "b" * 64)), ((1, good), (2, good)), ((1,),)):
            with self.subTest(pins=pins), mock.patch.object(cr, "PINS", pins), no_reads():
                self.refuses("trust_config_invalid", cr.load)

    def test_missing_registry(self):
        with box.consumed() as folder:
            (folder / "consumed_registry_v1.json").unlink()
            self.refuses("registry_unavailable", cr.load)

    def test_unreadable_registry(self):
        with box.consumed(), mock.patch.object(Path, "read_bytes", side_effect=PermissionError("secret path")):
            self.refuses("registry_unavailable", cr.load)

    def test_wrong_hash_refuses_before_parsing(self):
        with box.consumed(), mock.patch.object(cr, "PINS", ((1, "0" * 64),)), \
                mock.patch.object(cr.json, "loads", side_effect=AssertionError("parsed before trusted")) as parse:
            self.refuses("registry_untrusted", cr.load)
            parse.assert_not_called()

    def test_empty_truncated_and_invalid_json(self):
        good = cr.canonical_bytes(box.registry_record())
        for data, code in ((b"", "registry_empty"), (b" \n", "registry_empty"), (good[:40], "registry_invalid"),
                           (b"{not json", "registry_invalid"), (b"\xff\xfe", "registry_invalid"),
                           (b"[]", "registry_invalid"), (b"null", "registry_invalid"),
                           (good.replace(b'"version":1', b'"version":1,"version":1'), "registry_invalid"),  # repeated key
                           (b" " + good, "registry_invalid")):  # not the one deterministic encoding
            with self.subTest(code=code, size=len(data)), box.pinned(data):
                self.refuses(code, cr.load)

    def test_modification_after_validation_is_detected(self):
        with box.consumed() as folder:
            self.assertTrue(cr.require_clean(["syn-fresh"], ["Synthetic fresh text."]))
            path = folder / "consumed_registry_v1.json"
            path.write_bytes(path.read_bytes() + b" ")
            self.refuses("registry_untrusted", cr.require_clean, ["syn-fresh"], ["Synthetic fresh text."])

    def test_versions_are_a_union_and_none_may_go_missing(self):
        files = [cr.canonical_bytes(box.registry_record(ids=[f"syn-old-{v}"], version=v)) for v in (1, 2)]
        with box.pinned(*files) as folder:
            self.assertEqual(cr.load().identity["version"], 2)
            for v in (1, 2):
                self.refuses("consumed_match", cr.require_clean, [f"syn-old-{v}"])
            (folder / "consumed_registry_v1.json").unlink()
            self.refuses("registry_unavailable", cr.require_clean, ["syn-fresh"])

    def test_environment_cannot_replace_the_pins(self):
        fake = {"CONSUMED_REGISTRY": "x", "CENTI_CONSUMED_PINS": "x", "PINS": "x"}
        with box.inactive(), mock.patch.dict(os.environ, fake):
            self.refuses("trust_config_invalid", cr.load)


class SchemaTests(GuardCase):
    def test_unknown_format_normalisation_and_version(self):
        for key, value in (("format", "centi-consumed-registry/2"), ("normalisation", "centi-match/2"),
                           ("version", 2), ("version", True), ("version", "1")):
            with self.subTest(key=key, value=value):
                self.file_refuses("registry_version_unknown", lambda r: r.update({key: value}))

    def test_missing_fields(self):
        for key in box.registry_record():
            with self.subTest(key=key):
                self.file_refuses("registry_invalid", lambda r: r.pop(key))
        self.file_refuses("registry_invalid", lambda r: r["counts"].pop("ids"))
        self.file_refuses("registry_invalid", lambda r: r["created"].pop("date"))
        self.file_refuses("registry_invalid", lambda r: r["sources"][0].pop("records"))

    def test_unexpected_fields(self):
        for key in ("text", "labels", "split", "usernames", "permission_status"):
            with self.subTest(key=key):
                self.file_refuses("registry_invalid", lambda r: r.update({key: []}))
        self.file_refuses("registry_invalid", lambda r: r["sources"][0].update(url="x"))

    def test_duplicate_ids(self):
        self.file_refuses("duplicate_id", lambda r: r["ids"].append(r["ids"][0]))

    def test_duplicate_fingerprints(self):
        for key in ("text_sha256", "match_sha256"):
            with self.subTest(key=key):
                self.file_refuses("duplicate_fingerprint", lambda r: r[key].append(r[key][0]))

    def test_malformed_hashes(self):
        for key in ("text_sha256", "match_sha256"):
            for bad in ("xyz", "A" * 64, "a" * 63, 7, None, "a" * 64 + "\n"):
                with self.subTest(key=key, bad=bad):
                    self.file_refuses("registry_invalid", lambda r: r[key].__setitem__(0, bad))
        self.file_refuses("registry_invalid", lambda r: r["sources"][0].update(sha256="0"))

    def test_inconsistent_counts(self):
        for key in ("records", "ids", "text_sha256", "match_sha256"):
            for bad in (0, 99, True, "2"):
                with self.subTest(key=key, bad=bad):
                    self.file_refuses("registry_invalid", lambda r: r["counts"].update({key: bad}))

    def test_invalid_types_order_and_identifying_ids(self):
        for change in (lambda r: r.update(ids={}), lambda r: r.update(sources={}), lambda r: r.update(counts=[]),
                       lambda r: r["ids"].reverse(), lambda r: r["ids"].__setitem__(0, "@someone"),
                       lambda r: r["ids"].__setitem__(0, "https://example.invalid/1"),
                       lambda r: r["ids"].__setitem__(0, "Not-Canonical"),
                       lambda r: r["created"].update(date="2000-02-30")):
            self.file_refuses("registry_invalid", change)

    def test_empty_collections(self):
        for key in ("sources", "ids", "text_sha256", "match_sha256"):
            with self.subTest(key=key):
                self.file_refuses("registry_empty", lambda r: r.update({key: []}))

    def test_encoding_is_deterministic(self):
        r = box.registry_record(ids=["syn-b", "syn-a"])
        self.assertEqual(cr.canonical_bytes(r), cr.canonical_bytes(dict(reversed(list(r.items())))))


class MatchTests(GuardCase):
    def test_id_match_alone(self):
        with box.consumed(ids=["syn-old"]):
            for cid in ("syn-old", "  SYN-Old "):
                self.refuses("consumed_match", cr.require_clean, [cid], ["Synthetic completely different text."])

    def test_exact_text_match_alone(self):
        text = "Synthetic exact consumed text."
        with box.consumed(hashes=[cr.sha256(text.encode("utf-8"))]):  # no normalised fingerprint for it
            self.refuses("consumed_match", cr.require_clean, ["syn-renamed"], [text])
            cr.require_clean(["syn-renamed"], [text.upper()])  # shows the match above was the exact key

    def test_normalised_match_alone(self):
        with box.consumed(texts=["Synthetic parcel was late"]):
            self.refuses("consumed_match", cr.require_clean, ["syn-renamed"], [" synthetic  PARCEL was late "])

    def test_formatting_variants_match(self):
        cases = {
            "case": ("Synthetic Good Service", "sYNTHETIC gOOD sERVICE"),
            "full case folding": ("Synthetic straße", "SYNTHETIC STRASSE"),
            "whitespace": ("Synthetic good service", "  Synthetic\tgood \n service "),
            "NFC and NFD": ("Synthetic café", "Synthetic café"),
            "NFKC": ("Synthetic ok 10", "Ｓynthetic ｏｋ １０"),
            "HTML entity": ("Synthetic fish & chips", "Synthetic fish &amp; chips"),
            "soft hyphen": ("Synthetic delivery", "Synthetic deli­very"),
            "zero width": ("Synthetic delivery", "Synthetic deli​‌‍very"),
            "bidi controls": ("Synthetic delivery", "‮Synthetic⁦ delivery⁩"),
            "word joiner and BOM": ("Synthetic delivery", "﻿Synthetic deli⁠very"),
            "variation selector": ("Synthetic love ❤", "Synthetic love ❤️"),
        }
        for name, (old, new) in cases.items():
            with self.subTest(name), box.consumed(texts=[old]):
                self.refuses("consumed_match", cr.require_clean, ["syn-new"], [new])

    def test_meaningful_differences_are_preserved(self):
        base = "Synthetic @a #tag café \U0001F600 5 https://example.invalid/a."
        with box.consumed(texts=[base]):
            for a, z in ((".", "!"), ("café", "cafe"), ("\U0001F600", "\U0001F622"), ("5", "6"), ("@a", "@b"),
                         ("#tag", "tag"), ("invalid/a", "invalid/b")):
                with self.subTest(change=a):
                    cr.require_clean(["syn-new"], [base.replace(a, z)])

    def test_html_is_unescaped_once_only(self):
        self.assertEqual(cr.match_text(["a &amp;amp; b"]), ["a &amp; b"])

    def test_normalisation_golden_value(self):  # a Python or Unicode change that alters keys must fail here
        self.assertEqual(cr.match_text(["  Ｈello​ &amp;  WORLD­!\n"]), ["hello & world!"])

    def test_empty_fingerprints_refuse(self):
        for ids, texts in ((["syn-a"], [""]), (["syn-a"], ["  \n"]), (["syn-a"], ["​﻿"]), ([" "], ["x"])):
            with self.subTest(ids=ids, texts=texts):
                self.refuses("fingerprint_empty", cr.require_clean, ids, texts)

    def test_unusable_input_is_never_zero_matches(self):
        for args in (([None],), (["syn-a"], [float("nan")]), (["syn-a"], ["\ud800"]), ((), (), ["not-a-hash"])):
            self.refuses("guard_failed", cr.require_clean, *args)
        self.refuses("guard_failed", cr.require_frame, pd.DataFrame({"unrelated": ["x"]}))

    def test_clean_records_pass_with_a_synthetic_pin(self):
        with box.consumed(ids=["syn-old"], texts=["Synthetic old text."]):
            identity = cr.require_clean(["syn-new"], ["Synthetic new text."])
        self.assertEqual(identity["version"], 1)

    def test_candidate_duplicates(self):
        self.refuses("duplicate_id", cr.require_distinct, ["syn-a", "SYN-A"], ["one", "two"])
        self.refuses("duplicate_fingerprint", cr.require_distinct, ["syn-a", "syn-b"], ["a & b", "a &amp; b"])

    def test_errors_never_expose_records(self):
        cid, text = "syn-private-marker", "Synthetic private marker sentence."
        exact = cr.sha256(text.encode("utf-8"))
        with box.consumed(ids=[cid], texts=[text]):
            for args in (([cid],), ((), [text]), ((), (), [exact])):
                shown = repr(self.refuses("consumed_match", cr.require_clean, *args))
                for secret in (cid, text, exact):
                    self.assertNotIn(secret, shown)
            shown = repr(cr.load())
            for secret in (cid, text, exact):
                self.assertNotIn(secret, shown)


CLI = (adjudication, annotation_readiness, dm, export_annotations, import_twitter_batch, import_twitter_reviews,
       independent_review, prepare_x_fresh_batch, privacy_review, progressive_release, review_worksheet,
       second_review, sm)


class InactiveTests(GuardCase):
    """Phase 1 as shipped: no pins, so every guarded stage refuses before reading."""

    def test_every_command_refuses(self):
        calls = [(m.main, ()) for m in CLI] + [(es.main, (mode, "x")) for mode in ("preview", "freeze", "verify")]
        calls += [(ep.main, (mode,)) for mode in ("check", "evaluate", "compare")]
        calls += [(m.main, ("--help",)) for m in CLI]
        for main, args in calls:
            with self.subTest(main=main.__module__, args=args), box.inactive(), no_reads():
                code, out, err = run(main, *args)
                self.assertEqual((code, out), (1, ""))
                self.assertEqual(err, f"REFUSED: trust_config_invalid: {cr.REASONS['trust_config_invalid']}\n")

    def test_every_python_stage_refuses(self):
        x = object()
        calls = {
            "load_checked": (cr.load_checked, x), "export_canonical": (export_canonical, x),
            "publish_csv": (export_annotations.publish_csv, x, x), "write_json_once": (dm.write_json_once, x, x),
            "readiness": (annotation_readiness.build_report, [x]),
            "batch import": (import_twitter_batch.convert, x), "review import": (import_twitter_reviews.convert, x),
            "staging": (prepare_x_fresh_batch.stage, x, x), "privacy plan": (privacy_review.plan, x, x),
            "privacy apply": (privacy_review.apply, x, x, "s", "h"),
            "working file": (dm._working, x), "snapshot": (dm.snapshot, x, x, "v"), "manifest verify": (dm.verify, x),
            "eligible pool": (es.eligible_pool, x, False), "preview": (es.preview, x, False),
            "freeze": (es.freeze, x, False, x), "set verify": (es.verify, x), "set inspect": (es.inspect_set, x),
            "check": (ep.check_inputs, x, x), "evaluate": (ep.evaluate, x, x, x, x), "compare": (ep.compare, x, x, [x]),
            "split derive": (sm.derive, x, x, x, "i"), "split load": (sm.load, x),
            "split rows": (sm.load_rows, x, x, x), "split hashes": (sm.pinned_problems, x),
        }
        for name, (fn, *args) in calls.items():
            with self.subTest(name), box.inactive(), no_reads():
                self.refuses("trust_config_invalid", fn, *args)


class RetiredTests(unittest.TestCase):
    def test_python_readers_refuse_before_access(self):
        x = object()
        for fn, args, error in ((ep.official_split, (x, x, x), ep.Refused), (x470.build_pool, (), x470.Refused),
                                (x470.make_split, (x,), x470.Refused), (v1_en_improvement._parts, (), ep.Refused),
                                (v1_en_improvement.run_analyse, (x, x), ep.Refused)):
            for pins in (box.inactive(), box.consumed()):  # retired whether or not the registry is active
                with self.subTest(fn=fn.__name__), pins, no_reads():
                    with self.assertRaises(error) as caught:
                        fn(*args)
                    self.assertEqual(str(caught.exception), cr.HISTORICAL_RETIRED)

    def test_reader_commands_refuse_before_access(self):
        for main, args in ((x470.main, ("check",)), (x470.main, ()), (v1_en_improvement.main, ("analyse", "out")),
                           (v1_en_improvement.main, ("--help",)), (verify_backend_inference.main, ("tfidf", "m", "o"))):
            with self.subTest(main=main.__module__, args=args), box.inactive(), no_reads():
                self.assertEqual(run(main, *args), (1, "", f"REFUSED: {cr.HISTORICAL_RETIRED}\n"))

    def test_external_scoring_refuses_before_access(self):
        with box.inactive(), no_reads():
            with self.assertRaisesRegex(ValueError, "External-prediction scoring is retired"):
                es.evaluation_report(object(), object(), object())
            for args in (("evaluate", "m", "p", "--train", "t"), ("--train", "t", "evaluate")):
                self.assertEqual(run(es.main, *args), (1, "", f"REFUSED: {cr.EXTERNAL_SCORING_RETIRED}\n"))


class StageMatchTests(GuardCase):
    """One consumed row refuses the whole input, whatever its status, language or place."""

    def setUp(self):
        tmp = data_tempdir()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.work = frame(record(1), record(2, language="hi", review_status="rejected"))
        self.old = self.work.loc[1, "comment_id"]  # rejected and not English: checked all the same

    def save(self, df, name="work.csv"):
        df.to_csv(self.dir / name, index=False, encoding="utf-8")
        return self.dir / name

    def test_frame_stages_refuse(self):
        work = self.save(self.work)
        calls = {"export": (export_canonical, self.work), "read": (cr.load_checked, work),
                 "publish": (export_annotations.publish_csv, self.work, self.dir / "out.csv"),
                 "readiness": (annotation_readiness.build_report, [work]),
                 "snapshot": (dm.snapshot, work, [], "v"), "preview": (es.preview, self.work, False, ["en"]),
                 "freeze": (es.freeze, self.work, False, work, ["en"])}
        for name, (fn, *args) in calls.items():
            with self.subTest(name), box.consumed(ids=[self.old]):
                self.refuses("consumed_match", fn, *args)
        self.assertEqual([p.name for p in self.dir.iterdir()], ["work.csv"])

    def test_export_command_writes_nothing(self):
        work, out = self.save(self.work), self.dir / "out.csv"
        with box.consumed(ids=[self.old]):
            code, stdout, err = run(export_annotations.main, work, out)
        self.assertEqual((code, stdout), (1, ""))
        self.assertIn("consumed_match", err)
        self.assertNotIn(self.old, err)
        self.assertFalse(out.exists())

    def test_importers_refuse_the_raw_source(self):
        text = "Synthetic raw consumed text."
        values = {"#": "1", "Language": "English", "Sentiment": "positive", "Comment (original text)": text,
                  "Review (original text)": text, "Date": "2000-01-01"}
        for module in (import_twitter_batch, import_twitter_reviews):
            src = self.save(pd.DataFrame([{c: values.get(c, "") for c in module.SOURCE_COLUMNS}]), "src.csv")
            with self.subTest(module=module.__name__), box.consumed(texts=[text]):
                self.refuses("consumed_match", module.convert, src)

    def test_staging_refuses_before_excluding_the_known_duplicate(self):
        prep, text = prepare_x_fresh_batch, "Synthetic raw consumed text."
        src, ref = self.dir / "src.csv", self.save(frame(record(1, text=text)), "ref.csv")
        with open(src, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(prep.SOURCE_COLUMNS)
            w.writerow(["1", "Positive", text, "synthetic_user", "2000-01-01", ""])
        with box.consumed(texts=[text]):
            self.refuses("consumed_match", prep.stage, src, [ref])

    def test_privacy_review_checks_original_and_redacted_text(self):
        original, redacted = "Synthetic original words.", "Synthetic redacted words."
        work = frame(record(1, text=original, anonymized="no", review_status="pending"))
        sheet = pd.DataFrame([[work.loc[0, "comment_id"], work.loc[0, "language"], original, "redact", redacted, ""]],
                             columns=privacy_review.SHEET_COLUMNS)
        for old in (original, redacted):
            with self.subTest(old=old), box.consumed(texts=[old]):
                self.refuses("consumed_match", privacy_review.plan, sheet, work)

    def test_redaction_log_matches_by_original_hash(self):
        old = cr.sha256(b"Synthetic text before redaction.")
        log = pd.DataFrame({"comment_id": ["syn-renamed"], "original_text_sha256": [old], "new_text_sha256": ["c" * 64]})
        with box.consumed(hashes=[old]):
            self.refuses("consumed_match", cr.require_frame, log)

    def test_changed_file_is_refused(self):
        path = self.save(self.work)
        _, sha = cr.read_checked(path)
        self.save(self.work.head(1))
        self.refuses("dataset_changed", cr.require_unchanged, path, sha)
        self.refuses("source_changed", cr.require_unchanged, path, sha, "source_changed")


class SandboxTests(unittest.TestCase):
    def test_everything_is_outside_the_real_data_folder(self):
        for path in (box.data_dir(), cr.REGISTRY_DIR, tempfile.gettempdir()):
            self.assertFalse(box.in_real_data(path), path)

    def test_tripwire_rejects_real_data_access(self):
        probe = Path(box.REAL_DATA) / "_synthetic_probe_never_created"
        touched = []
        with mock.patch.object(box, "_active", [touched]), self.assertRaises(AssertionError):
            probe.open("rb")  # the audit event fires before the operating system opens anything
        self.assertEqual(touched, ["open"])


if __name__ == "__main__":
    unittest.main()
