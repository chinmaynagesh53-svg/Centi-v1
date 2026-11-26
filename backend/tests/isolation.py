"""Test-only isolation for modules that write files. SYNTHETIC paths and records only.

A module that uses it has:

    def setUpModule():
        unittest.enterModuleContext(isolated())

It adds to registry_sandbox.sandbox(). While active, temporary files go to the project's .cache/tmp and the module
fails if a test changes a path outside it, touches the project's data, docs, artifacts, models, logs, trained
models or caches, or starts a process or network connection. Links are resolved first.

shortcut: audit events don't cover stat, imports made before setUpModule or native I/O; use OS-level isolation
if tests ever need real data nearby.
"""

import contextlib
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

from backend.tests.registry_sandbox import sandbox

TEMPLATE = "synthetic_annotation_template.csv"
DECISIONS = ("synthetic_decision_a.md", "synthetic_decision_b.md")
# Written out, not imported, so a change to the production schema fails the template tests.
TEMPLATE_HEADER = ("comment_id,text,language,source_category,collection_date,source_reference,anonymized,"
                   "collection_method,annotator_1,label_1,annotator_2,label_2,uncertain,adjudicator,"
                   "adjudicated_label,review_status,notes")

_PROJECT = Path(__file__).resolve().parents[2]
_TEMP_DIR = str(_PROJECT / ".cache" / "tmp")
_TEMP = os.path.normcase(_TEMP_DIR)
_PRIVATE = [os.path.normcase(_PROJECT / d)
            for d in ("data", "docs", "artifacts", "models", "logs", "backend/trained_models", ".cache")]
_READS = {"os.listdir", "os.scandir"}
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
# The argument that names a directory entry, and the argument whose target must also be inside the temp root.
_ENTRY = {"os.remove": (0,), "os.rmdir": (0,), "os.rename": (0, 1), "os.link": (1,), "os.symlink": (1,),
          "_winapi.CreateJunction": (1,)}
_TARGET = {"os.mkdir": (0,), "os.truncate": (0,), "os.chmod": (0,), "os.utime": (0,), "os.link": (0,),
           "shutil.copyfile": (1,), "_winapi.CreateJunction": (0,)}
_EXTERNAL = ("subprocess.Popen", "os.system", "os.exec", "os.spawn", "os.startfile", "socket.connect",
             "socket.getaddrinfo")
_active: list[list[str]] = []


def _inside(path, root) -> bool:
    return path == root or path.startswith(root + os.sep)


def _full(path) -> str:
    return os.path.normcase(os.path.realpath(os.fsdecode(path)))


def _entry(path) -> str:
    # A link is changed where it stands, not where it points.
    parent, name = os.path.split(os.path.abspath(os.fsdecode(path)))
    return os.path.normcase(os.path.join(os.path.realpath(parent), name))


def _forbidden(event, args) -> bool:
    if event.startswith(_EXTERNAL):
        return True
    if event == "open" or event in _READS:
        if not isinstance(args[0], (str, bytes, os.PathLike)):  # already-open descriptor, or the working folder
            return False
        name = os.fsdecode(args[0])
        if name.lower() == os.devnull.lower():
            return False
        path = _full(name)
        if _inside(path, _TEMP):
            return False
        if event == "open" and args[2] & _WRITE_FLAGS:
            return True
        return any(_inside(p, root) for p in (path, _entry(name)) for root in _PRIVATE)
    changed = [_entry(args[i]) for i in _ENTRY.get(event, ())]
    changed += [_full(args[i]) for i in _TARGET.get(event, ()) if not isinstance(args[i], int)]
    if event == "os.symlink":  # a relative target starts from the link's folder
        changed.append(_full(os.path.join(os.path.dirname(os.fsdecode(args[1])), os.fsdecode(args[0]))))
    return not all(_inside(p, _TEMP) for p in changed)


def _guard(event, args):
    if _active and _forbidden(event, args):
        _active[-1].append(event)
        # No path or argument in the message: it could name a real file.
        raise AssertionError(f"test isolation blocked '{event}'")


sys.addaudithook(_guard)  # cannot be removed, so it does nothing unless isolated() is active


@contextlib.contextmanager
def isolated():
    os.makedirs(_TEMP, exist_ok=True)
    if _full(_TEMP) != _TEMP:
        raise AssertionError("the test temp root must not be a link")
    blocked: list[str] = []
    with mock.patch.object(tempfile, "tempdir", _TEMP_DIR),mock.patch.object(sys, "dont_write_bytecode", True):
        _active.append(blocked)
        try:
            with sandbox() as data:
                docs = data.parent / "docs"
                (docs / "templates").mkdir(parents=True)
                (docs / "decisions").mkdir()
                (docs / "templates" / TEMPLATE).write_text(TEMPLATE_HEADER + "\n", encoding="utf-8")
                for name in DECISIONS:
                    (docs / "decisions" / name).write_text("Synthetic decision record.\n", encoding="utf-8")
                yield data
        finally:
            _active.pop()
    assert not blocked, f"test isolation blocked: {blocked}"
