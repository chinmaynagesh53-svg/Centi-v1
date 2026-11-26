"""Test-only sandbox for code behind the consumed-record guard. SYNTHETIC records only.

A module that tests guarded code has:

    def setUpModule():
        unittest.enterModuleContext(sandbox())

While it is active the registry, its pins and the data/ folder are throwaway copies in the system temp folder,
and any attempt to open, list or write inside the project's real data/ fails the test and the module. The pins
made here exist only inside mock.patch; nothing here can become a production pin.

Call guarded commands in-process. A subprocess would lose the patches and, once the real registry is
activated, would read it.
"""

import contextlib
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

from scripts import consumed_registry as cr
from scripts import export_annotations

REAL_DATA = os.path.normcase(os.path.abspath(Path(__file__).resolve().parents[2] / "data"))
# Never used by a fixture, so the default registry matches no fixture record.
BASE_ID = "consumed-synthetic-base"
BASE_TEXT = "Synthetic consumed registry baseline sentence."
_EVENTS = {"open", "os.listdir", "os.scandir", "os.mkdir", "os.remove", "os.rename", "os.link"}
_active: list[list[str]] = []


def in_real_data(path) -> bool:
    full = os.path.normcase(os.path.abspath(os.fsdecode(path)))
    return full == REAL_DATA or full.startswith(REAL_DATA + os.sep)


def _tripwire(event, args):
    if _active and event in _EVENTS:
        for value in args[:2]:  # source and destination for rename and link
            if isinstance(value, (str, bytes, os.PathLike)) and in_real_data(value):
                _active[-1].append(event)
                raise AssertionError(f"a test tried '{event}' inside the real data/ folder")


sys.addaudithook(_tripwire)  # cannot be removed, so it does nothing unless a sandbox is active


def registry_record(ids=(), texts=(), hashes=(), version=1) -> dict:
    ids = sorted({cr.stable_id(i) for i in (BASE_ID, *ids)})
    texts = [BASE_TEXT, *texts]
    exact = sorted({*hashes, *(cr.sha256(t.encode("utf-8")) for t in texts)})
    match = sorted({cr.sha256(k.encode("utf-8")) for k in cr.match_text(texts)})
    return {"format": cr.FORMAT, "normalisation": cr.NORMALISATION, "version": version,
            "created": {"date": "2000-01-01", "decision": "synthetic-test-only"},
            "sources": [{"name": "synthetic_source.csv", "sha256": "ab" * 32, "records": len(ids)}],
            "ids": ids, "text_sha256": exact, "match_sha256": match,
            "counts": {"records": len(ids), "ids": len(ids), "text_sha256": len(exact), "match_sha256": len(match)}}


@contextlib.contextmanager
def pinned(*files: bytes):
    """Registry versions 1, 2, ... with exactly these bytes, trusted inside this context only."""
    with tempfile.TemporaryDirectory(prefix="centi_registry_test_") as d:
        assert not in_real_data(d)
        pins = []
        for version, data in enumerate(files, 1):
            (Path(d) / f"consumed_registry_v{version}.json").write_bytes(data)
            pins.append((version, cr.sha256(data)))
        with mock.patch.object(cr, "REGISTRY_DIR", Path(d)), mock.patch.object(cr, "PINS", tuple(pins)):
            yield Path(d)


def consumed(ids=(), texts=(), hashes=()):
    """A trusted synthetic registry that also holds these records."""
    return pinned(cr.canonical_bytes(registry_record(ids, texts, hashes)))


def inactive():
    """The production state in Phase 1: no pins."""
    return mock.patch.object(cr, "PINS", ())


def data_dir() -> Path:
    if not _active or in_real_data(export_annotations.DATA_DIR):
        raise AssertionError("use registry_sandbox.sandbox(): tests never write under the real data/")
    return export_annotations.DATA_DIR


@contextlib.contextmanager
def sandbox():
    with tempfile.TemporaryDirectory(prefix="centi_data_test_") as d:
        data = Path(d).resolve() / "data"
        assert not in_real_data(data), "the system temp folder must be outside data/"
        (data / "samples").mkdir(parents=True)
        with consumed(), mock.patch.object(export_annotations, "DATA_DIR", data):
            touched: list[str] = []
            _active.append(touched)
            try:
                yield data
            finally:
                _active.pop()
        assert not touched, f"the real data/ folder was touched: {touched}"
