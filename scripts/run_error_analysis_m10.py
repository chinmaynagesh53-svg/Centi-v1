"""RETIRED M10: paired error analysis of the M9 models. The command line, main() and every stage refuse
before reading or writing.
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402
from scipy.stats import binomtest  # noqa: E402

from backend.app.services.evaluation import evaluate_predictions  # noqa: E402
from scripts import run_experiment_m9 as m9  # noqa: E402
from scripts.validate_dataset import SENTIMENT_LABELS  # noqa: E402

M9 = ROOT / "artifacts" / "experiments" / "m9_single_review_196"
MODELS = {"tfidf_logreg": "TF-IDF + LogReg", "xlm_roberta": "XLM-RoBERTa"}
# (split seed, training seed). Run 1 keeps the M9 split to isolate training randomness;
# runs 2-3 change both, so they also show how much a different 30-record test set moves the scores.
SEED_RUNS = [(42, 1), (1, 1), (2, 2)]


def m9_hashes() -> dict:
    raise m9.EvaluationRefused(m9.RETIRED)
    return {str(p.relative_to(M9)).replace("\\", "/"): m9.sha256(p) for p in sorted(M9.rglob("*")) if p.is_file()}


def stage_seeds(out: Path) -> None:
    raise m9.EvaluationRefused(m9.RETIRED)
    runs = out / "seed_runs"
    runs.mkdir(parents=True, exist_ok=True)
    for split_seed, train_seed in SEED_RUNS:
        d = runs / f"split{split_seed}_train{train_seed}"
        if (d / "result_xlm_roberta.json").exists():
            print(f"seeds: {d.name} already done, skipping", flush=True)
            continue
        # The M9 stages read these two seeds and record them in their result files.
        m9.SPLIT_SEED, m9.TRAIN_SEED = split_seed, train_seed
        print(f"seeds: {d.name}", flush=True)
        m9.stage_tfidf(d)
        m9.stage_xlmr(d)


def load_preds(folder: Path) -> pd.DataFrame:
    """Test-split predictions of both models, joined on comment_id (validated to be the same ID set)."""
    raise m9.EvaluationRefused(m9.RETIRED)
    t = {k: pd.read_csv(folder / f"predictions_{k}.csv", dtype=str, keep_default_na=False) for k in MODELS}
    for k in MODELS:
        t[k] = t[k][t[k]["split"] == "test"].set_index("comment_id")
        m9.require(t[k].index.is_unique, 't[k].index.is_unique')
    a, b = t["tfidf_logreg"], t["xlm_roberta"]
    m9.require(set(a.index) == set(b.index), "models were not evaluated on the same test IDs")
    b = b.loc[a.index]
    m9.require((a["sentiment"] == b["sentiment"]).all() and (a["language"] == b["language"]).all(), '(a["sentiment"] == b["sentiment"]).all() and (a["language"] == b["language"]).all()')
    return pd.DataFrame({"language": a["language"], "sentiment": a["sentiment"],
                         "tfidf_logreg": a["predicted"], "xlm_roberta": b["predicted"]})


def outcome(p: pd.DataFrame) -> pd.Series:
    t, x = p["tfidf_logreg"] == p["sentiment"], p["xlm_roberta"] == p["sentiment"]
    return pd.Series(["both_correct" if a and b else "both_incorrect" if not (a or b) else
                      "tfidf_only_correct" if a else "xlmr_only_correct" for a, b in zip(t, x)], index=p.index)


def mcnemar(p: pd.DataFrame) -> dict:
    o = outcome(p)
    b, c = int((o == "tfidf_only_correct").sum()), int((o == "xlmr_only_correct").sum())
    n = b + c
    res = {"records": len(p), "both_correct": int((o == "both_correct").sum()),
           "both_incorrect": int((o == "both_incorrect").sum()), "tfidf_only_correct": b, "xlmr_only_correct": c,
           "discordant_pairs": n, "test": "exact McNemar (two-sided binomial test on discordant pairs, p=0.5)"}
    res["p_value"] = round(float(binomtest(c, n, 0.5).pvalue), 4) if n else None
    return res


def per_group(p: pd.DataFrame, col: str, groups: list[str]) -> list[dict]:
    rows = []
    for g in groups:
        s = p[p[col] == g]
        row = {col: g, "test_records": len(s)}
        for k in MODELS:
            row[f"{k}_correct"] = int((s[k] == s["sentiment"]).sum())
            row[f"{k}_accuracy"] = round(row[f"{k}_correct"] / len(s), 4) if len(s) else None
        o = outcome(s)
        row["xlmr_only_correct"] = int((o == "xlmr_only_correct").sum())
        row["tfidf_only_correct"] = int((o == "tfidf_only_correct").sum())
        row["net_xlmr_gain"] = row["xlmr_only_correct"] - row["tfidf_only_correct"]
        rows.append(row)
    return rows


def class_metrics(p: pd.DataFrame) -> tuple[list[dict], dict]:
    raise m9.EvaluationRefused(m9.RETIRED)
    df = p[["sentiment", "language"]]
    ev = {k: evaluate_predictions(df, p[k].tolist())["overall"] for k in MODELS}
    rows = []
    for lab in SENTIMENT_LABELS:
        r = {"class": lab, "support": ev["tfidf_logreg"]["per_class"][lab]["support"]}
        for k in MODELS:
            for m in ("precision", "recall", "f1"):
                r[f"{k}_{m}"] = ev[k]["per_class"][lab][m]
        r["f1_difference_xlmr_minus_tfidf"] = (round(r["xlm_roberta_f1"] - r["tfidf_logreg_f1"], 4)
                                               if None not in (r["xlm_roberta_f1"], r["tfidf_logreg_f1"]) else None)
        rows.append(r)
    return rows, {k: ev[k]["confusion_matrix"] for k in MODELS}


def seed_summary(out: Path) -> list[dict]:
    raise m9.EvaluationRefused(m9.RETIRED)
    rows = []
    runs = [("M9 (reference)", 42, 42, M9)] + [
        (f"split{s}_train{t}", s, t, out / "seed_runs" / f"split{s}_train{t}") for s, t in SEED_RUNS]
    for name, s, t, d in runs:
        if not (d / "predictions_xlm_roberta.csv").exists():
            rows.append({"run": name, "split_seed": s, "train_seed": t, "status": "not run"})
            continue
        p = load_preds(d)
        res = {k: json.loads((d / f"result_{k}.json").read_text(encoding="utf-8")) for k in MODELS}
        row = {"run": name, "split_seed": s, "train_seed": t, "status": "done",
               "test_ids_same_as_m9": set(p.index) == set(load_preds(M9).index)}
        for k in MODELS:
            ov = res[k]["test"]["overall"]
            row[f"{k}_test_accuracy"], row[f"{k}_test_macro_f1"] = ov["accuracy"], ov["macro_f1"]
            row[f"{k}_val_macro_f1"] = res[k]["validation"]["overall"]["macro_f1"]
        row["xlmr_best_epoch"] = res["xlm_roberta"].get("best_epoch")
        row["xlmr_train_minutes"] = round(res["xlm_roberta"]["train_seconds"] / 60, 1)
        mc = mcnemar(p)
        row.update({"xlmr_only_correct": mc["xlmr_only_correct"], "tfidf_only_correct": mc["tfidf_only_correct"],
                    "mcnemar_p": mc["p_value"]})
        rows.append(row)
    return rows


def fmt(v) -> str:
    return "—" if v is None else f"{v:.2f}" if isinstance(v, float) else str(v)


def table(rows: list[dict], cols: list[str], heads: list[str]) -> list[str]:
    return ["| " + " | ".join(heads) + " |", "|" + "---|" * len(heads)] + [
        "| " + " | ".join(fmt(r.get(c)) for c in cols) + " |" for r in rows]


def render(r: dict) -> str:
    mc = r["mcnemar"]
    L = ["# M10 — Error analysis and reliability of the M9 models", "",
         "**RESEARCH ONLY.** Based on the M9 experiment (196 single-annotator records, 30-record test set). "
         "No comment text is reproduced; records are referred to by ID only. Nothing here selects a production model.", "",
         f"Created {r['created_utc']}. M9 artifacts were only read; their SHA-256 hashes were identical "
         f"before and after this analysis ({len(r['m9_artifact_sha256'])} files).", "",
         "## 1. Same test records", "",
         f"Both models were evaluated on the same {mc['records']} test IDs, with identical gold labels and languages "
         "(checked by the script, which refuses to continue otherwise).", "",
         "## 2. Paired outcomes", ""]
    L += table([{"o": k, "n": mc[k]} for k in ("both_correct", "xlmr_only_correct", "tfidf_only_correct",
                                                 "both_incorrect")], ["o", "n"], ["Outcome", "Test records"])
    L += ["", "IDs per outcome are in `record_outcomes.csv` and listed here:", ""]
    for k, ids in r["outcome_ids"].items():
        L.append(f"- **{k}** ({len(ids)}): {', '.join(ids) or 'none'}")
    L += ["", "## 3. Paired statistical test", "",
          f"Exact McNemar test on the {mc['discordant_pairs']} records where the models disagree on correctness: "
          f"XLM-R alone right {mc['xlmr_only_correct']}, TF-IDF alone right {mc['tfidf_only_correct']}, "
          f"**two-sided p = {mc['p_value']}**.", ""]
    L += [f"- {x}" for x in r["statistical_limitations"]]
    L += ["", "## 4. Per-class comparison (test)", ""]
    L += table(r["per_class"], ["class", "support", "tfidf_logreg_precision", "tfidf_logreg_recall",
                                "tfidf_logreg_f1", "xlm_roberta_precision", "xlm_roberta_recall", "xlm_roberta_f1",
                                "f1_difference_xlmr_minus_tfidf"],
               ["Class", "n", "TF-IDF P", "TF-IDF R", "TF-IDF F1", "XLM-R P", "XLM-R R", "XLM-R F1", "F1 diff"])
    L += ["", "Where the gain comes from, by gold class:", ""]
    L += table(r["per_class_paired"], ["sentiment", "test_records", "tfidf_logreg_correct", "xlm_roberta_correct",
                                       "xlmr_only_correct", "tfidf_only_correct", "net_xlmr_gain"],
               ["Gold class", "n", "TF-IDF right", "XLM-R right", "XLM-R only", "TF-IDF only", "Net XLM-R gain"])
    for k, cm in r["confusion_matrices"].items():
        L += ["", f"Confusion matrix — {MODELS[k]} (rows = gold, columns = predicted):", "",
              "| gold \\ pred | " + " | ".join(cm["labels"]) + " |", "|" + "---|" * (len(cm["labels"]) + 1)]
        L += [f"| {lab} | " + " | ".join(str(v) for v in row) + " |"
              for lab, row in zip(cm["labels"], cm["rows_true_columns_predicted"])]
    L += ["", "## 5. Per-language comparison (test)", ""]
    L += table(r["per_language"], ["language", "test_records", "tfidf_logreg_accuracy", "xlm_roberta_accuracy",
                                   "xlmr_only_correct", "tfidf_only_correct", "net_xlmr_gain"],
               ["Language", "n", "TF-IDF acc", "XLM-R acc", "XLM-R only", "TF-IDF only", "Net XLM-R gain"])
    L += ["", "## 6. Where the advantage is concentrated", ""] + [f"- {x}" for x in r["concentration"]]
    L += ["", "## 7. Repeated-seed runs", "", r["seed_feasibility"], ""]
    L += table(r["seed_runs"], ["run", "split_seed", "train_seed", "tfidf_logreg_test_accuracy",
                                "tfidf_logreg_test_macro_f1", "xlm_roberta_test_accuracy", "xlm_roberta_test_macro_f1",
                                "xlm_roberta_val_macro_f1", "xlmr_best_epoch", "xlmr_only_correct",
                                "tfidf_only_correct", "mcnemar_p"],
               ["Run", "Split seed", "Train seed", "TF-IDF acc", "TF-IDF F1", "XLM-R acc", "XLM-R F1",
                "XLM-R val F1", "Best epoch", "XLM-R only", "TF-IDF only", "McNemar p"])
    L += [""] + [f"- {x}" for x in r["seed_findings"]]
    L += ["", "## 8. Limitations", ""] + [f"- {x}" for x in r["limitations"]]
    L += ["", "## 9. Recommended next experimental step", ""] + [f"- {x}" for x in r["next_step"]]
    return "\n".join(L) + "\n"


REPORT_FILES = ["record_outcomes.csv", "per_class_comparison.csv", "per_language_comparison.csv",
                "seed_runs_summary.csv", "paired_comparison.json", "error_analysis_report.md"]


def stage_report(out: Path) -> None:
    raise m9.EvaluationRefused(m9.RETIRED)
    existing = [f for f in REPORT_FILES if (out / f).exists()]
    if existing:  # checked before anything is written, so a rerun never overwrites part of a report
        sys.exit(f"ERROR: report file(s) already exist in {out}: {existing}; choose a new folder")
    before = m9_hashes()
    out.mkdir(parents=True, exist_ok=True)
    p = load_preds(M9)
    split = pd.read_csv(M9 / "split_manifest.csv", dtype=str, keep_default_na=False)
    m9.require(set(split.loc[split["split"] == "test", "comment_id"]) == set(p.index), "test IDs differ from split manifest")
    o = outcome(p)
    mc = mcnemar(p)
    per_class, cms = class_metrics(p)
    langs = ["en", "es", "ru", "hi"]
    r = {"experiment": "m10_error_analysis", "source_experiment": str(M9.relative_to(ROOT)).replace("\\", "/"),
         "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
         "suitability": "research only; not for production model selection",
         "test_ids_identical": True, "mcnemar": mc,
         "outcome_ids": {k: sorted(o.index[o == k]) for k in
                         ("both_correct", "xlmr_only_correct", "tfidf_only_correct", "both_incorrect")},
         "per_class": per_class, "per_class_paired": per_group(p, "sentiment", SENTIMENT_LABELS),
         "per_language": per_group(p, "language", langs), "confusion_matrices": cms,
         "seed_runs": seed_summary(out)}
    r["statistical_limitations"] = [
        f"Only {mc['discordant_pairs']} discordant records carry the test's information; one or two records "
        "changing would move the p-value substantially.",
        "The test only compares correct/incorrect; it ignores which wrong label was chosen.",
        "The 30 test records were one random split of 196; the M9 validation gap (XLM-R validation macro F1 0.72 "
        "vs test 0.86) shows how much a different 30 records can move the numbers.",
        "Per-class and per-language subsets (3-14 records) are far too small for separate significance tests; "
        "none were run.",
        "Labels come from one annotator, so 'correct' means 'agrees with that annotator'.",
    ]
    pl = {x["language"]: x for x in r["per_language"]}
    pc = {x["sentiment"]: x for x in r["per_class_paired"]}
    gain = mc["xlmr_only_correct"] - mc["tfidf_only_correct"]
    r["concentration"] = [
        f"Net XLM-R gain over the whole test set: {gain} records.",
        "By gold class: " + ", ".join(f"{k} {v['net_xlmr_gain']:+d} (n={v['test_records']})" for k, v in pc.items()) + ".",
        "By language: " + ", ".join(f"{k} {v['net_xlmr_gain']:+d} (n={v['test_records']})"
                                    for k, v in pl.items() if v["test_records"]) + "; no Hindi test records.",
    ]
    if out.joinpath("seed_runs").exists():
        r["seed_feasibility"] = (
            "Feasibility: one XLM-R run took about 23 minutes on this 4-thread CPU with about 1-2 GB of free RAM "
            "(M9 measured). Three further runs (about 75 minutes) were judged practical; more were not, given "
            "the memory headroom. The pipeline, data policy (same 196 records) and configuration are the M9 ones, "
            "unchanged; only the seeds differ. No setting was tuned and checkpoints were chosen on validation only. "
            "Run split42_train1 keeps the M9 split and changes only the training seed; the other two use a new "
            "split, so their test sets differ from M9's.")
    else:
        r["seed_feasibility"] = "Repeated-seed runs were not performed."
    done = [x for x in r["seed_runs"] if x["status"] == "done"]
    r["seed_findings"] = seed_findings(done)
    r["limitations"] = [
        "196 records, 30 in test: all estimates have wide uncertainty.",
        "Single annotator; no adjudication or approval; labels are not independently verified.",
        "No Hindi records in any M9 validation/test set; Hindi performance is unknown.",
        "Russian (6) and mixed (3) test counts are too small to support any class- or language-level claim.",
        "Records remain anonymized=no; trained seed-run models may memorise personal details and stay local.",
    ]
    r["next_step"] = [
        "Do not choose a production model from these results.",
        "The highest-value next step is more approved, ideally double-annotated data, with a larger fixed test "
        "set (at least about 100 records per language and enough mixed and Hindi examples), so a paired test "
        "has enough discordant records to be informative.",
        "Until then, keep comparing both models with the same repeated-split protocol used here, reporting the "
        "spread across runs, not one split.",
    ]
    m9.write_new(out / "record_outcomes.csv", p.assign(outcome=o).reset_index().to_csv(index=False))
    pd.DataFrame(per_class).to_csv(out / "per_class_comparison.csv", index=False, mode="x")
    pd.DataFrame(r["per_language"]).to_csv(out / "per_language_comparison.csv", index=False, mode="x")
    if done:
        pd.DataFrame(r["seed_runs"]).to_csv(out / "seed_runs_summary.csv", index=False, mode="x")
    after = m9_hashes()
    m9.require(before == after, "M9 artifacts changed during analysis")
    r["m9_artifact_sha256"] = after
    r["script_sha256"] = m9.sha256(Path(__file__))
    m9.write_json(out / "paired_comparison.json", r)
    m9.write_new(out / "error_analysis_report.md", render(r))
    print(f"report: McNemar p={mc['p_value']}, discordant {mc['discordant_pairs']}, seed runs done {len(done)}")


def seed_findings(done: list[dict]) -> list[str]:
    if len(done) < 2:
        return ["Not enough runs for a spread estimate."]
    f = []
    for k in MODELS:
        acc = [x[f"{k}_test_accuracy"] for x in done]
        f1 = [x[f"{k}_test_macro_f1"] for x in done if x[f"{k}_test_macro_f1"] is not None]
        f.append(f"{MODELS[k]}: test accuracy {min(acc):.2f}-{max(acc):.2f}, macro F1 {min(f1):.2f}-{max(f1):.2f} "
                 f"across {len(done)} runs.")
    wins = sum(x["xlm_roberta_test_macro_f1"] > x["tfidf_logreg_test_macro_f1"] for x in done)
    f.append(f"XLM-R had the higher test macro F1 in {wins} of {len(done)} runs.")
    sig = sum(x["mcnemar_p"] is not None and x["mcnemar_p"] < 0.05 for x in done)
    f.append(f"McNemar p < 0.05 in {sig} of {len(done)} runs (uncorrected for multiple runs).")
    return f


def main() -> None:
    raise m9.EvaluationRefused(m9.RETIRED)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=["seeds", "report"])
    ap.add_argument("output_dir", type=Path)
    a = ap.parse_args()
    out = a.output_dir if a.output_dir.is_absolute() else ROOT / a.output_dir
    m9.require(out.resolve().is_relative_to((ROOT / "artifacts").resolve()), "output must be under artifacts/ (gitignored)")
    m9.refuse_historical(out)
    {"seeds": stage_seeds, "report": stage_report}[a.stage](out)


if __name__ == "__main__":
    sys.exit(f"ERROR: {m9.RETIRED}")  # before argument parsing, so --help shows the reason too
