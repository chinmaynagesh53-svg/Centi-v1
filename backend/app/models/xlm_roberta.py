"""Model B: XLM-RoBERTa (FacebookAI/xlm-roberta-base) fine-tuned for four-class overall sentiment.

Same interface as TfidfBaseline (train / predict / save / load), so eval_pipeline.py applies the same
provenance, leakage and integrity checks to both. Settings follow the M9/M10 experiments
(scripts/run_experiment_m9.py XLMR_CFG): the epoch kept is the one with the best macro F1 on a seeded,
stratified validation slice of the training data passed in (never the frozen evaluation set).
The base model is loaded offline only (local_files_only); download it beforehand.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from backend.app.models.tfidf_baseline import TRAINING_BLOCKED
from backend.app.schemas.sentiment import Prediction
from scripts.validate_dataset import SENTIMENT_LABELS, validate

MODEL_NAME = "xlm_roberta"
BASE_MODEL = "FacebookAI/xlm-roberta-base"
WEIGHTS_FILE = "model.safetensors"
METADATA_FILE = "metadata.json"
BASE_FILES = ["config.json", "sentencepiece.bpe.model", "tokenizer.json", "tokenizer_config.json", "model.safetensors"]
CONFIG = {"max_length": 128, "batch_size": 8, "epochs": 10, "learning_rate": 3e-5, "weight_decay": 0.01,
          "warmup_ratio": 0.1, "freeze_word_embeddings": True, "grad_clip_norm": 1.0, "class_weighted_loss": "balanced",
          "validation_fraction": 0.15, "seed": 42,
          "checkpoint_selection": "best validation macro F1 (earliest epoch on ties)"}
MIN_MEMORY_GB = 5.0  # free RAM + page file needed to fine-tune on CPU (as in M9)
EVAL_BATCH_SIZE = 16


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class CheckpointError(ValueError):
    """A saved model was refused. `code` is a stable reason code; the message never quotes comment text."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def load_base():
    """(tokenizer, 4-label model, base revision) from the local Hugging Face cache; never downloads."""
    from huggingface_hub import snapshot_download
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    local = snapshot_download(BASE_MODEL, local_files_only=True, allow_patterns=BASE_FILES)
    model = AutoModelForSequenceClassification.from_pretrained(
        local, num_labels=4, id2label=dict(enumerate(SENTIMENT_LABELS)),
        label2id={lb: i for i, lb in enumerate(SENTIMENT_LABELS)})
    return AutoTokenizer.from_pretrained(local), model, Path(local).name


class XlmRoberta:
    def __init__(self, tokenizer, model, info: dict):
        self.tokenizer, self.model, self.info = tokenizer, model, info

    @classmethod
    def train(cls, df: pd.DataFrame, config: dict | None = None) -> "XlmRoberta":
        """Fine-tune on a labelled dataset. Refuses invalid data, a missing label or too little memory."""
        raise RuntimeError(TRAINING_BLOCKED)
        import psutil
        import torch
        from sklearn.model_selection import train_test_split
        from transformers import get_linear_schedule_with_warmup

        from backend.app.services.evaluation import evaluate_predictions

        cfg = dict(CONFIG if config is None else config)
        errors, _ = validate(df)
        if errors:
            raise ValueError("Training data failed validation: " + "; ".join(errors))
        if missing := [lb for lb in SENTIMENT_LABELS if lb not in set(df["sentiment"])]:
            raise ValueError(f"Training data has no records for label(s): {missing}")
        mem = psutil.virtual_memory().available / 2**30 + psutil.swap_memory().free / 2**30
        if mem < MIN_MEMORY_GB:
            raise ValueError(f"only {mem:.1f} GB free RAM + page file (< {MIN_MEMORY_GB} GB needed); not attempted")

        torch.manual_seed(cfg["seed"])
        tr, va = train_test_split(df, test_size=cfg["validation_fraction"], stratify=df["sentiment"],
                                  random_state=cfg["seed"])
        tok, model, revision = load_base()
        if cfg["freeze_word_embeddings"]:  # most parameters; freezing keeps optimiser memory ~2 GB lower
            model.roberta.embeddings.word_embeddings.weight.requires_grad_(False)
        self = cls(tok, model, {"config": cfg})  # predict() during training reads max_length from here
        y = torch.tensor([SENTIMENT_LABELS.index(s) for s in tr["sentiment"]])
        loss_fn = torch.nn.CrossEntropyLoss(weight=len(y) / (4 * torch.bincount(y, minlength=4).float()))
        bs, epochs = cfg["batch_size"], cfg["epochs"]
        steps = math.ceil(len(tr) / bs) * epochs
        trainable = [p for p in model.parameters() if p.requires_grad]
        opt = torch.optim.AdamW(trainable, lr=cfg["learning_rate"], weight_decay=cfg["weight_decay"])
        sched = get_linear_schedule_with_warmup(opt, int(steps * cfg["warmup_ratio"]), steps)
        gen = torch.Generator().manual_seed(cfg["seed"])
        texts, frozen = tr["text"].tolist(), {n for n, p in model.named_parameters() if not p.requires_grad}
        history, best = [], None
        for epoch in range(1, epochs + 1):
            model.train()
            order = torch.randperm(len(texts), generator=gen).tolist()
            for i in range(0, len(order), bs):
                idx = order[i:i + bs]
                loss = loss_fn(model(**self._encode([texts[j] for j in idx])).logits, y[idx])
                loss.backward()
                torch.nn.utils.clip_grad_norm_(trainable, cfg["grad_clip_norm"])
                opt.step(), sched.step(), opt.zero_grad()
            f1 = evaluate_predictions(va, [p.label for p in self.predict(va["text"].tolist())])["overall"]["macro_f1"]
            history.append({"epoch": epoch, "validation_macro_f1": f1})
            if best is None or (f1 if f1 is not None else -1.0) > best[1]:
                # frozen weights never change, so only the trained ones are kept
                best = (epoch, f1 if f1 is not None else -1.0,
                        {k: v.detach().clone() for k, v in model.state_dict().items() if k not in frozen})
        model.load_state_dict(best[2], strict=False)
        self.info = {"base_model": BASE_MODEL, "base_model_revision": revision, "config": cfg,
                     "training": {"rows": len(tr), "validation_rows": len(va), "best_epoch": best[0],
                                  "history": history}}
        return self

    def _encode(self, texts: list[str]):
        # the checkpoint's own setting, not the module default: a model trained with another length keeps it
        return self.tokenizer(texts, truncation=True, max_length=self.info["config"]["max_length"], padding=True,
                              return_tensors="pt")

    def truncates(self, text: str) -> bool:
        """True when predict() reads only the first max_length tokens of this text (special tokens counted,
        as in _encode). Tokenizes only; prediction is unchanged."""
        return len(self.tokenizer(text)["input_ids"]) > self.info["config"]["max_length"]

    def predict(self, texts: list[str]) -> list[Prediction]:
        import torch

        if isinstance(texts, (str, bytes)):
            raise ValueError("texts must be a list of strings, not a single string")
        for i, text in enumerate(texts):
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"Input {i} is not a non-empty string")
        labels = [self.model.config.id2label[i] for i in range(4)]
        results = []
        self.model.eval()
        with torch.no_grad():
            for i in range(0, len(texts), EVAL_BATCH_SIZE):
                for row in self.model(**self._encode(texts[i:i + EVAL_BATCH_SIZE])).logits.softmax(-1).tolist():
                    best = max(range(4), key=row.__getitem__)
                    results.append(Prediction(label=labels[best], confidence=row[best],
                                              probabilities=dict(zip(labels, row))))
        return results

    def save(self, directory: Path, training_rows: int) -> None:
        """Write the weights, config and tokenizer plus metadata.json with every file's sha256. Never overwrites."""
        import torch
        import transformers

        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        if any(directory.iterdir()):
            raise FileExistsError(f"{directory} is not empty; choose a new folder")
        self.model.save_pretrained(directory)
        self.tokenizer.save_pretrained(directory)
        files = {p.name: _sha256(p) for p in sorted(directory.iterdir())}
        metadata = {"model": MODEL_NAME, "labels": [self.model.config.id2label[i] for i in range(4)],
                    "training_rows": training_rows, "transformers_version": transformers.__version__,
                    "torch_version": torch.__version__, **self.info, "files": files, "sha256": files[WEIGHTS_FILE]}
        with (directory / METADATA_FILE).open("x", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)

    @classmethod
    def load(cls, directory: Path) -> "XlmRoberta":
        """Load a model saved by save(). Refuses (CheckpointError) a changed, missing or extra file, other library
        versions, a missing max_length, weights the checkpoint does not contain, or other labels. Never downloads."""
        import torch
        import transformers
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        directory = Path(directory)
        metadata = json.loads((directory / METADATA_FILE).read_text(encoding="utf-8"))
        if metadata.get("model") != MODEL_NAME:
            raise CheckpointError("model_type_mismatch", f"{directory} does not contain a {MODEL_NAME} model")
        files = metadata.get("files") or {}
        # an extra file (e.g. pytorch_model.bin, added_tokens.json) could change what transformers loads;
        # training_provenance.json is written beside the model by eval_pipeline.py and never read by transformers
        present = {p.name for p in directory.iterdir()} - {METADATA_FILE, "training_provenance.json"}
        if WEIGHTS_FILE not in files or present != set(files) or files[WEIGHTS_FILE] != metadata.get("sha256"):
            raise CheckpointError("files_mismatch",
                                  "model files do not match the ones listed in its metadata; refusing to load")
        if changed := [n for n, sha in files.items() if _sha256(directory / n) != sha]:
            raise CheckpointError("hash_mismatch",
                                  f"model file(s) {changed} do not match their metadata hash; refusing to load")
        # same rule as TF-IDF's scikit-learn check: another version may load the weights differently
        for lib, installed in (("torch", torch.__version__), ("transformers", transformers.__version__)):
            if metadata.get(f"{lib}_version") != installed:
                raise CheckpointError("library_version_mismatch",
                                      f"model was saved with {lib} {metadata.get(f'{lib}_version')}, "
                                      f"installed is {installed}; install that version or retrain")
        max_length = (metadata.get("config") or {}).get("max_length")
        if not isinstance(max_length, int) or isinstance(max_length, bool) or max_length < 1:
            raise CheckpointError("config_invalid", "metadata has no valid config.max_length; refusing to load")
        model, info = AutoModelForSequenceClassification.from_pretrained(
            directory, local_files_only=True, output_loading_info=True)
        # transformers fills missing or wrongly shaped weights with random values and only warns
        if info.get("missing_keys") or info.get("mismatched_keys"):
            raise CheckpointError("weights_incomplete",
                                  "checkpoint lacks trained weights for part of the model (they would be random); "
                                  "refusing to load")
        if [model.config.id2label[i] for i in range(4)] != SENTIMENT_LABELS:
            raise CheckpointError("labels_mismatch", "Loaded model does not predict exactly the four sentiment labels")
        return cls(AutoTokenizer.from_pretrained(directory, local_files_only=True), model, metadata)
