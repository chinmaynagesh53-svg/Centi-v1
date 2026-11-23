"""Technical backend verification of one saved model. RETIRED: every call refuses before loading a model.

Its latency texts were the consumed historical validation records (consumed_registry.HISTORICAL_RETIRED).
Ordinary inference through classify_csv.py and the API is unaffected. Exit 1 = refused.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

T_START = time.perf_counter()
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend/tests"))

import io, json, os, platform, shutil, statistics, tempfile  # noqa: E401,E402

import psutil  # noqa: E402

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

LABELS = ["positive", "negative", "neutral", "mixed"]


def _mb(b: int) -> float:
    return round(b / 2**20, 1)


def _peak(proc) -> int:
    m = proc.memory_info()
    return getattr(m, "peak_wset", m.rss)  # Windows peak working set; RSS elsewhere


def main(argv=None) -> int:
    from scripts.consumed_registry import HISTORICAL_RETIRED
    print(f"REFUSED: {HISTORICAL_RETIRED}", file=sys.stderr)
    return 1
    args = argv or sys.argv[1:]
    research = "--research" in args
    args = [a for a in args if a != "--research"]
    if len(args) != 3 or args[0] not in ("tfidf", "xlmr"):
        print(__doc__, file=sys.stderr)
        return 1
    model_type, model_dir, out = args[0], Path(args[1]).resolve(), Path(args[2]).resolve()
    if out.exists():
        print(f"REFUSED: {out} exists", file=sys.stderr)
        return 1
    proc, checks = psutil.Process(), {}
    rss0 = proc.memory_info().rss

    from backend.app.models.loader import load_model  # import cost counts toward the cold load
    t0 = time.perf_counter()
    clf, info = load_model(model_dir, model_type, research=research)
    load_s, cold_s = time.perf_counter() - t0, time.perf_counter() - T_START
    rss_loaded = proc.memory_info().rss
    checks["loaded"] = True
    checks["provenance"] = {"production_provenance_valid": info["production"], "problem": info["provenance_problem"],
                            "research_load": research}

    from scripts import eval_pipeline as ep
    sp = ep.official_split(ROOT / "data/manifests/dataset_v1_en_merged_01.json",
                           ROOT / "data/evaluation/eval_v1_en_01/manifest.json", ROOT / "data/splits/split_v1_en_01.json")
    texts = sp["validation"][0]["text"].tolist()

    # single-comment inference and the output contract
    one = clf.predict(texts[:1])
    p = one[0]
    checks["single_output_contract"] = (len(one) == 1 and p.label in LABELS and 0 <= p.confidence <= 1
                                        and set(p.probabilities) == set(LABELS)
                                        and abs(sum(p.probabilities.values()) - 1) < 1e-6
                                        and p.confidence == max(p.probabilities.values()))
    batch = clf.predict(texts)
    checks["batch_count"] = len(batch) == len(texts)
    checks["all_four_labels_predicted"] = sorted({b.label for b in batch}) == sorted(LABELS)
    # padding inside an XLM-R batch can move confidences in the last decimals, never the label
    checks["batch_equals_single"] = all(a.label == b.label and abs(a.confidence - b.confidence) < 1e-4
                                        for a, b in zip(batch[:8], [clf.predict([t])[0] for t in texts[:8]]))
    again = clf.predict(texts)
    checks["repeatable"] = [b.label for b in batch] == [b.label for b in again] and max(
        abs(a.confidence - b.confidence) for a, b in zip(batch, again)) < 1e-9
    checks["empty_list"] = clf.predict([]) == []
    refused = {}
    for name, bad in (("empty_string", [""]), ("whitespace", ["   "]), ("none", [None]), ("number", [123]),
                      ("bare_string", "not a list")):
        try:
            clf.predict(bad)
            refused[name] = False
        except ValueError:
            refused[name] = True
        except Exception as exc:  # noqa: BLE001 - recorded, not raised: an unexpected type is a finding
            refused[name] = f"unexpected {type(exc).__name__}"
    checks["invalid_input_refused_with_ValueError"] = refused

    # latency (warm)
    singles = []
    for t in (texts * 2)[:100]:
        s = time.perf_counter()
        clf.predict([t])
        singles.append(time.perf_counter() - s)
    s = time.perf_counter()
    clf.predict(texts)
    batch165_s = time.perf_counter() - s
    big = (texts * 7)[:1000]
    s = time.perf_counter()
    clf.predict(big)
    batch1000_s = time.perf_counter() - s
    singles.sort()

    # FastAPI path with invented fixture rows only
    from fastapi.testclient import TestClient
    from synthetic_data import training_frame
    from backend.app.api import app as api
    jobs = Path(tempfile.mkdtemp(prefix="_tmp_api_jobs_", dir=ROOT / "logs"))
    try:
        frame = training_frame(1)[["comment_id", "text", "language"]]
        client = TestClient(api.create_app(model_type, model_dir, research, jobs_dir=jobs), base_url="http://127.0.0.1")
        health = client.get("/api/health").json()
        status = client.get("/api/model").json()
        r = client.post("/api/classify", files={"file": ("fixture.csv", io.BytesIO(frame.to_csv(index=False).encode()),
                                                         "text/csv")})
        body = r.json()
        rows = client.get(f"/api/jobs/{body['job_id']}/rows").json() if r.status_code == 200 else {}
        bad = client.post("/api/classify", files={"file": ("x.txt", io.BytesIO(b"a"), "text/plain")})
        checks["api"] = {"health": health == {"status": "ok"}, "model_status": status.get("status"),
                         "classify_http": r.status_code,
                         "classified": (body.get("summary") or {}).get("classified"), "rows": len(frame),
                         "rows_have_labels": all(x.get("overall_sentiment") in LABELS for x in rows.get("rows", [])),
                         "non_csv_refused_415": bad.status_code == 415,
                         "production_flag": body.get("production")}
    finally:
        shutil.rmtree(jobs, ignore_errors=True)

    files = [f for f in model_dir.rglob("*") if f.is_file()]
    weights = [f for f in files if f.name in ("model.joblib", "model.safetensors")]
    report = {
        "model_type": model_type, "model_dir": str(model_dir.relative_to(ROOT)), "weights_sha256": info["weights_sha256"],
        "conditions": {"cpu": platform.processor(), "logical_cpus": psutil.cpu_count(),
                       "physical_cpus": psutil.cpu_count(logical=False),
                       "ram_total_gb": round(psutil.virtual_memory().total / 2**30, 2),
                       "ram_available_gb_at_end": round(psutil.virtual_memory().available / 2**30, 2),
                       "device": "cpu", "python": platform.python_version(),
                       "note": "single process, other user applications running; one measurement run"},
        "checks": checks,
        "timing_seconds": {"cold_start_to_loaded_incl_imports": round(cold_s, 3), "load_model_call": round(load_s, 3),
                           "single_median": round(statistics.median(singles), 5),
                           "single_p95": round(singles[94], 5), "single_max": round(singles[-1], 5),
                           "batch_165": round(batch165_s, 3), "batch_1000": round(batch1000_s, 3),
                           "per_1000_comments": round(batch1000_s, 3)},
        "memory_mb": {"rss_before_load": _mb(rss0), "rss_after_load": _mb(rss_loaded),
                      "rss_end": _mb(proc.memory_info().rss), "peak": _mb(_peak(proc))},
        "artifact_size_bytes": {"weights": sum(f.stat().st_size for f in weights),
                                "all_files": sum(f.stat().st_size for f in files)},
        "not_performed": ["registration in backend/trained_models", "production selection", "config change",
                          "deployment"],
    }
    flat = [v for k, v in checks.items() if isinstance(v, bool)] + list(refused.values()) + [
        checks["api"]["health"], checks["api"]["classify_http"] == 200, checks["api"]["rows_have_labels"],
        checks["api"]["non_csv_refused_415"], checks["api"]["classified"] == len(frame)]
    report["all_checks_passed"] = all(x is True for x in flat)
    with open(out, "x", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    print(json.dumps({k: report[k] for k in ("all_checks_passed", "timing_seconds", "memory_mb")}, indent=1))
    return 0 if report["all_checks_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
