"""Model A: TF-IDF + Logistic Regression, four-class overall sentiment baseline.

TfidfLinearSvm is the same TF-IDF features with a linear SVM instead (a validation candidate for
scripts/eval_pipeline.py train-validate). It has no probabilities, so it predicts labels only."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from pathlib import Path

import joblib
import pandas as pd
import sklearn
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC

from backend.app.schemas.sentiment import Prediction
from scripts.validate_dataset import SENTIMENT_LABELS, validate

MODEL_NAME = "tfidf_logreg"
SVM_MODEL_NAME = "tfidf_linearsvm"
MODEL_FILE = "model.joblib"
METADATA_FILE = "metadata.json"
# Same text as scripts/eval_pipeline.py, which imports this module and so cannot be imported here.
TRAINING_BLOCKED = ("Training is temporarily blocked because consumed evaluation records cannot yet be reliably "
                    "excluded. Resolve the consumed-set safeguard before training.")


def preprocess(text: str) -> str:
    """Unicode-normalise, collapse whitespace, casefold.

    It is stored inside the pipeline, so training and inference always share it.
    """
    return " ".join(unicodedata.normalize("NFC", text).split()).casefold()


def build_pipeline(classifier=None) -> Pipeline:
    """TF-IDF features + `classifier` (default: the baseline Logistic Regression)."""
    return Pipeline([
        # Character n-grams work across Latin, Devanagari and Cyrillic scripts without a tokenizer.
        ("tfidf", TfidfVectorizer(preprocessor=preprocess, analyzer="char_wb",
                                  ngram_range=(2, 5), sublinear_tf=True)),
        ("clf", classifier if classifier is not None else LogisticRegression(max_iter=1000, class_weight="balanced")),
    ])


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _check_texts(texts) -> None:
    if isinstance(texts, (str, bytes)):  # a bare string would otherwise be classified character by character
        raise ValueError("texts must be a list of strings, not a single string")
    for i, text in enumerate(texts):
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Input {i} is not a non-empty string")


class TfidfBaseline:
    name = MODEL_NAME
    probability_outputs = True

    def __init__(self, pipeline: Pipeline):
        self.pipeline = pipeline

    @staticmethod
    def new_classifier():
        return None  # build_pipeline()'s Logistic Regression

    @classmethod
    def train(cls, df: pd.DataFrame, **clf_params) -> "TfidfBaseline":
        """Fit on a labelled dataset (comment_id,text,language,sentiment).

        clf_params override classifier settings (e.g. C=0.5); none = the unchanged baseline.
        Refuses data that fails scripts/validate_dataset.py or lacks any of the four labels.
        It does not judge whether the dataset is large enough; callers decide that.
        """
        raise RuntimeError(TRAINING_BLOCKED)
        errors, _ = validate(df)
        if errors:
            raise ValueError("Training data failed validation: " + "; ".join(errors))
        missing = [label for label in SENTIMENT_LABELS if label not in set(df["sentiment"])]
        if missing:
            raise ValueError(f"Training data has no records for label(s): {missing}")
        pipeline = build_pipeline(cls.new_classifier()).set_params(**{f"clf__{k}": v for k, v in clf_params.items()})
        return cls(pipeline.fit(df["text"].tolist(), df["sentiment"].tolist()))

    def predict(self, texts: list[str]) -> list[Prediction]:
        _check_texts(texts)
        if not texts:
            return []
        classes = list(self.pipeline.classes_)
        results = []
        for row in self.pipeline.predict_proba(texts):
            best = int(row.argmax())
            results.append(Prediction(
                label=classes[best],
                confidence=float(row[best]),
                probabilities={c: float(p) for c, p in zip(classes, row)},
            ))
        return results

    def predict_labels(self, texts: list[str]) -> list[str]:
        return [p.label for p in self.predict(texts)]

    def save(self, directory: Path, training_rows: int) -> None:
        """Write model.joblib plus metadata.json (labels, versions, file hash). Never overwrites."""
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        model_path = directory / MODEL_FILE
        if model_path.exists():
            raise FileExistsError(f"A model already exists in {directory}; choose a new folder")
        joblib.dump(self.pipeline, model_path)
        metadata = {
            "model": self.name,
            "labels": list(self.pipeline.classes_),
            "training_rows": training_rows,
            "sklearn_version": sklearn.__version__,
            "sha256": _sha256(model_path),
        }
        (directory / METADATA_FILE).write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path) -> "TfidfBaseline":
        """Load a model saved by save().

        joblib uses pickle, which can run code. Only load from trusted local folders.
        The hash check rejects files that were changed or corrupted after saving.
        """
        directory = Path(directory)
        model_path = directory / MODEL_FILE
        metadata = json.loads((directory / METADATA_FILE).read_text(encoding="utf-8"))
        if metadata.get("model") != cls.name:
            raise ValueError(f"{directory} does not contain a {cls.name} model")
        if _sha256(model_path) != metadata.get("sha256"):
            raise ValueError("Model file does not match its metadata hash; refusing to load")
        if metadata.get("sklearn_version") != sklearn.__version__:
            raise ValueError(
                f"Model was saved with scikit-learn {metadata.get('sklearn_version')}, "
                f"installed is {sklearn.__version__}; retrain the model"
            )
        pipeline = joblib.load(model_path)
        if sorted(pipeline.classes_) != sorted(SENTIMENT_LABELS):
            raise ValueError("Loaded model does not predict exactly the four sentiment labels")
        return cls(pipeline)


class TfidfLinearSvm(TfidfBaseline):
    """Same TF-IDF features, linear SVM classifier. Labels only: an SVM has no calibrated probabilities,
    and none are invented, so predict() (which returns confidences) refuses; use predict_labels()."""
    name = SVM_MODEL_NAME
    probability_outputs = False

    @staticmethod
    def new_classifier():
        return LinearSVC(class_weight="balanced", max_iter=10000, random_state=42)

    def predict(self, texts: list[str]) -> list[Prediction]:
        raise ValueError(f"{self.name} produces no probabilities or confidences; use predict_labels()")

    def predict_labels(self, texts: list[str]) -> list[str]:
        _check_texts(texts)
        return [str(label) for label in self.pipeline.predict(texts)] if texts else []
