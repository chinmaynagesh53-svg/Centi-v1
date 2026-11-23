# Retrospective research provenance attestation: xlmr_tv_v1_en_01

**RESEARCH-ONLY — NOT APPROVED FOR PRODUCTION.**

> Permission disclosure: "permission not obtained; used under the project owner's accepted risk for non-commercial education."

This document describes an existing XLM-RoBERTa research checkpoint (epoch 8), what is known about its origin, and what is not known. It was written after training, from surviving local evidence.

It is **not**:

- a production provenance record;
- a new training run record;
- independent verification of model performance;
- permission or licensing approval;
- model selection or production approval.

| Item | Detail | Evidence |
|---|---|---|
| Date prepared | 2026-11-22 | Recorded |
| Prepared by | Claude, an AI assistant, at the project owner's instruction. Not independently reviewed or signed. | Recorded |
| Authorization | The owner selected "Option A": preserve the existing checkpoint without retraining, and authorized this document. | Owner-reported |
| Training run | 2026-11-21, 19:32:18 to 21:39:32 UTC | Recorded |

## Evidence labels

| Label | Meaning |
|---|---|
| **Verified** | Checked against local bytes or current code while preparing this document. It does not mean independently audited. |
| **Verified (Phase 2)** | Checked in the read-only Phase 2 investigation of 2026-11-22 and not repeated here. |
| **Recorded** | Stated by project records and not reproduced. Run records are unsigned and were written by the process they describe. |
| **Owner-reported** | Rests on a statement or decision of the project owner. |
| **Derived** | Calculated or inferred from the evidence. |
| **Unknown** | No sufficient evidence was found. |

Phase 1 (possible test-set contamination) and Phase 2 (training provenance) were read-only investigations reported to the owner in conversation, not saved as project files. Their relevant findings are restated here.

## 1. Checkpoint identity

Location: `artifacts/evaluations/xlmr_tv_v1_en_01/model/`

Weights SHA-256: `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990` (1,112,211,160 bytes)

| File | SHA-256 | Finding | Evidence |
|---|---|---|---|
| `model.safetensors` | `88c61b5e9e5c2d6bf0313f2da521a19411213f1e0051f200242b52ed5ac6a990` | Matches run record and metadata | Verified |
| `config.json` | `6f6e704ca0ba6ff1b64c3c6ab846c19f45b30ca9b6f2d5ec4550f1092bfa110e` | Matches run record and metadata | Verified |
| `tokenizer.json` | `b7c3dd928f1e48cb67c2af5f9f7754e20704ed2ea20e7cb0b30ada3a4140532b` | Matches run record and metadata | Verified |
| `tokenizer_config.json` | `8e6ea43163ad400a2d33690361b109b21887323ca1f15d03b04fccc524bcadef` | Matches run record and metadata | Verified |
| `metadata.json` | `8f8ac8cf7abe614dd2aa542a47ee6ffd1b4846f8c489c7cf4727515c107b694c` | Current hash; the run record does not pin this file | Verified |

| Finding | Evidence |
|---|---|
| The checkpoint is linked by hash to the run record. This shows consistency, not tamper-proof origin. | Verified |
| Epoch 8 was kept, and the final validation metrics equal that epoch's logged values. | Recorded |
| That the saved weights are epoch 8 cannot be proved independently: no per-epoch checkpoints were saved. | Unknown |
| The weights differ from the five earlier saved XLM-RoBERTa checkpoints examined. | Verified (Phase 2) |
| Training started from base weights, not an earlier checkpoint. The current code loads only the base, and the first-epoch loss (1.3233) fits a new classifier head. | Derived |

## 2. Training configuration

| Setting | Value | Evidence |
|---|---|---|
| Architecture | `XLMRobertaForSequenceClassification`; 12 layers, 12 attention heads, hidden size 768 | Verified in saved config |
| Labels | 0 positive, 1 negative, 2 neutral, 3 mixed | Verified in saved config |
| Base model | `FacebookAI/xlm-roberta-base` | Recorded |
| Base revision | `e73636d4f797dec63c3081bb6ed5c7b0bb3f2089` | Recorded |
| Base weights in local cache for that revision | `6fd4797bc397c3b8b55d6bb5740366b57e6a3ce91c04c77f22aafc0c128e6feb` | Verified hash |
| Cached base files against the cached upstream manifest | All five match; not checked online | Verified (Phase 2) |
| Base revision pinning | Not pinned in code. The local cache's `main` reference is used and currently names the revision above. | Verified |
| Frozen parameters | Word embeddings only: 192,001,536 | Derived from the two recorded totals below |
| Frozen tensor unchanged from base | Byte-identical | Verified (Phase 2) |
| Trainable and total parameters | 86,045,188 of 278,046,724 | Recorded |
| Epochs | 10 run, no early stopping, epoch 8 kept | Recorded |
| Optimizer | AdamW | Recorded |
| Learning rate | 3e-5 | Recorded |
| Weight decay | 0.01 | Recorded |
| Schedule | Linear warm-up and decay; warm-up ratio 0.1; 96 of 960 steps | Recorded |
| Batch size | 8 training, 16 inference | Recorded |
| Maximum sequence length | 128 tokens | Verified in metadata and saved tokenizer |
| Loss | Cross-entropy, balanced weights from training part | Recorded |
| Class weights | positive 0.9409, negative 0.8451, neutral 1.1302, mixed 1.1506 | Recorded |
| Gradient clipping | 1.0 | Recorded |
| Dropout | 0.1 hidden and attention | Verified in saved config |
| Epoch-selection rule | Highest validation macro F1; earliest epoch on a tie | Recorded |
| Training seed | 42, one run | Recorded |
| Origin of settings | The model module states that they follow experiments M9 and M10 | Recorded |

### Environment

| Item | Value | Evidence |
|---|---|---|
| Operating system | Windows 11 (10.0.26300) | Recorded |
| Processor | CPU only; 2 physical and 4 logical cores; 2 PyTorch threads | Recorded |
| Memory | 7.75 GB RAM; peak use 99.9%; peak page file 3.27 GB | Recorded |
| Python | 3.14.7 | Recorded |
| PyTorch | 2.15.0+cpu | Recorded |
| Transformers | 5.23.0 | Recorded |
| Training time | 7,451.6 seconds (124.2 minutes) | Recorded |
| Versions of tokenizers, safetensors, huggingface_hub and NumPy at run time | Not in the run record | Unknown |

### Preprocessing and tokenizer

| Finding | Evidence |
|---|---|
| The current model path adds no text cleaning and uses the stored dataset text. | Verified |
| Truncation is on the right at 128 tokens. Padding is to the longest text in each batch. | Verified |
| Vocabulary, normalizer, special tokens and post-processor match the base tokenizer. | Verified (Phase 2) |
| Other serialization differences from the base appear to be a format migration. Equivalent behavior was not tested. | Derived |
| The number of truncated texts was not found. | Unknown |

## 3. Dataset provenance

| Item | Value | Evidence |
|---|---|---|
| Dataset | `centi_v1_en_canonical_01` | Recorded |
| Total records | 1,094 | Recorded |
| Training records | 764 | Recorded |
| Validation records | 165 | Recorded |
| Protected test records | 165 | Recorded |
| Split | `split_v1_en_01` | Recorded |
| Seed | 42 | Recorded |
| Language of training and validation | English only | Recorded |
| Canonical dataset SHA-256 | `3d6dbf96f770bb148ceac590dd15b0858b41836eb072e003e333b6b6eeb34205` | Recorded |
| Dataset manifest SHA-256 | `22d4ef465020f2eb180ada619455acf204d38319457d183146aaff9da09a546f` | Recorded |
| Working file SHA-256 | `aba1de5e1108022e913fc4c62a0b9b061b3fb7b0d0b20c53147176c1db0e6710` | Recorded |
| Split file SHA-256 | `69045dc2ad9e42fc4df58dbae5106ce8525c3677373c2dd9b5f2593871d66cf5` | Recorded |
| Split content SHA-256 | `e88eb668f0ff621f507061e4a5fda31751d72cac55d2e6b9af87e768b52a0fd8` | Recorded |
| Same dataset and split identities as the Logistic Regression run | Headers match; member lists not compared | Verified (Phase 2) |

**None of the dataset, manifest, working or split files was rehashed for this attestation.** Their identities are recorded, not independently verified.

| Class | Training | Validation | Evidence |
|---|---:|---:|---|
| Positive | 203 | 44 | Recorded |
| Negative | 226 | 49 | Recorded |
| Neutral | 169 | 36 | Recorded |
| Mixed | 166 | 36 | Recorded |
| **Total** | **764** | **165** | Recorded |

| Source batch | Eligible English records | Evidence |
|---|---:|---|
| 196-record batch and pilot | 101 | Recorded |
| TWX384 | 369 | Recorded |
| TWX627 | 624 | Derived by subtraction |

### Test isolation

| Finding | Evidence |
|---|---|
| The protected test was not scored by this run. | Recorded |
| The run record says the test was "not loaded". In the current code this means test rows were not parsed into fields or given to the model. | Verified in current code |
| The same code reads the whole canonical file into memory, reads the test ID list to skip those rows, and hashes the evaluation manifest as bytes. "Not loaded" does not mean "never in process memory". | Verified in current code |
| The run started about 30 minutes after the Logistic Regression protected-test result was recorded (19:02 UTC). | Recorded |
| Whether that result influenced the decision to run or configure XLM-RoBERTa was not established. | Unknown |

## 4. Existing performance

**These are validation results, not independent test results.**

| Measure on the 165 validation records | Result | Evidence |
|---|---:|---|
| Accuracy | 0.9152 | Recorded |
| Macro F1 | 0.9160 | Recorded |

- **Recorded:** validation chose the best of 10 epochs, and the [owner acceptance proposals](../decisions/v1_en_owner_acceptance_proposals.md) state that it also ranked 14 or more candidates.
- **Derived:** these figures are likely optimistic, and must not be compared directly with another model's test result.
- **Recorded:** training accuracy was 0.9961. It is a diagnostic on fitted data, not evidence of generalization.
- **Owner-reported:** a [0.90 validation-accuracy target](../decisions/v1_en_acceptance_target.md) exists. Meeting it is not production approval.
- **Unknown:** performance on independent English data, and on Hindi, Spanish and Russian. The model was not trained on the latter three languages.

## 5. Data overlap

| Finding | Evidence |
|---|---|
| Earlier experiments (M9 to M13 and a 470-record XLM-RoBERTa experiment) reused source batches later incorporated into the main dataset. | Recorded |
| The 470-record pool (101 + 369) is about 43% of the 1,094-record dataset. | Derived |
| **At least 140 of the 764 training records originate from previously used source batches.** | Derived |
| At least 305 of the 929 combined training and validation records originate from those batches. | Derived |
| **Individual record overlap with validation or protected test data has not been established.** | Unknown |
| **Earlier experimental results are not independent corroboration** of this checkpoint's performance. | Derived |
| No earlier experimental use of TWX627 was found in the documentation examined. This does not prove there was none. | Unknown |
| Whether earlier predictions influenced labels, or paraphrases cross the splits, was not determined. | Unknown |

The minimums come from class totals alone, without record membership. The dataset totals were read from the summary header of `data/manifests/dataset_v1_en_merged_01.json` in Phase 1 and not reread here. The earlier-pool totals are fixed in the 470-record experiment script. TWX627 cannot fill the training part, so the remainder must come from the earlier pool:

| Class | Dataset (Recorded) | Earlier pool (Recorded) | TWX627 (Derived) | Training (Recorded) | Minimum from earlier pool (Derived) |
|---|---:|---:|---:|---:|---:|
| Positive | 291 | 136 | 155 | 203 | 48 |
| Negative | 324 | 139 | 185 | 226 | 41 |
| Neutral | 241 | 107 | 134 | 169 | 35 |
| Mixed | 238 | 88 | 150 | 166 | 16 |
| **Total** | **1,094** | **470** | **624** | **764** | **140** |

The same subtraction on training plus validation gives 92 + 90 + 71 + 52 = 305. Both minimums assume that the recorded totals are correct and that all 470 pool positions carried into the dataset, as the Phase 1 reconciliation indicates. They show reuse at source-batch level. Reuse in training is not test leakage by itself.

## 6. Permission

| Finding | Evidence |
|---|---|
| Training: 0 records with verified permission; 764 under owner-accepted risk. | Recorded |
| Validation: 0 records with verified permission; 165 under owner-accepted risk. | Recorded |
| The run record limits use to "non-commercial educational use only" and says "do not redistribute the data or models trained on it". | Recorded |
| The [owner's decision](../decisions/permission_owner_accepted_risk.md) accepts the risk for non-commercial education and forbids selling, publishing or redistributing the data and models trained on it. The acceptance is revocable. | Owner-reported |
| The permission register now differs from the version pinned by the dataset manifest (details below). | Verified |
| Whether all 929 training and validation entries are unchanged in the current register was not checked. | Unknown |

**Owner-accepted risk is not granted permission, licensing or a redistribution right.**

Permission register SHA-256:

- Pinned (Recorded): `323b7d9e2d418339995e4001fb1a798bd9eed6d80d552930c4fb5da72c47d3e4`
- Current (Verified): `c2d88a653d8f10c333569ffe7c3c13794f9ba217713060588b7a143335ca40b6`

The current hash equals the one recorded after the 403-record fresh-batch append of 2026-11-22. That append is the likely cause of the difference (Derived).

## 7. Missing evidence

| Gap | Detail | Evidence |
|---|---|---|
| **No complete training-code provenance record** | The run hashed its wrapper script but not the imported training loop, model module or split loader. | Verified |
| **No independent test result for XLM-RoBERTa** | The run lists protected test evaluation as not performed. No independent result for this checkpoint was found. | Recorded |
| **No record-level overlap audit** | None was found or performed. | Unknown |
| **No independent reproducibility verification** | No rerun or rescoring was found or performed. The run notes that CPU reruns differ by a few predictions. | Unknown |
| **No production provenance record** | `training_provenance.json` is absent. The wrapper deliberately does not write one. | Verified |
| **No verified permission for broader production or redistribution use** | Zero records with verified permission; owner-accepted risk only. | Recorded |
| Fields that cannot be honestly backfilled as observed | Excluded-record counts, detailed isolation flags, run ID, exact command and search record. | Verified absent from the writer code |
| Source files not rechecked at training time | The run copied the source-batch and permission-register hashes from the dataset manifest. It rehashed only the canonical file, dataset manifest, split and evaluation manifest. | Verified in current code |
| Timing of the run plan | The improvement log says the plan preceded the results, but the file was last written afterwards. | Unknown |
| Other attempts | Deleted or unrecorded runs cannot be ruled out. | Unknown |

### Code identities

| File | Current SHA-256 (Verified) | Link to the run |
|---|---|---|
| `scripts/run_xlmr_train_validate.py` | `24e230df360df7fc1d0f5c606b177f929abeeb8b532198baa1be76218309f947` | Verified: matches the run record |
| `scripts/run_experiment_xlmr_470.py` | `54a7978187136ac4604c70ca47afc80cc80a1bada76b819b5c0f1a71b3e42a66` | Derived: matches the earlier 470-record run's record; not recorded by this run |
| `backend/app/models/xlm_roberta.py` | `6bfec98825e6f155d4d54ba6f3fe9c3a15847be9efbbbf3e37c1100d3832a487` | Unknown: not recorded by this run |
| `backend/app/services/evaluation.py` | `10f25f565e207fb8521ce69217af4c24413fb5b16af2467c4c39d8d1e6524c10` | Unknown: not recorded by this run |
| `scripts/eval_pipeline.py` | `85e15e735fc5213ad2ff31f294a685e55250b14a0be1d4f16bea260c19c91078` | Unknown: not recorded by this run |
| `scripts/split_membership.py` | `1cc6163b62efa46feb1d4bd96e8d70d086f218b31309b4229be61afb5223515a` | Unknown: not recorded by this run |

Current hashes do not prove which code ran. This is not a complete dependency list.

## 8. Production status

**RESEARCH-ONLY — NOT APPROVED FOR PRODUCTION.**

- **Verified:** there is no production provenance file in the model directory.
- **Verified in current code, not executed:** the loader refuses the model for production use for that reason.
- **Verified in current code, not executed:** the loader checks a provenance file's contents, not who wrote it. A well-formed handwritten file could therefore make this model report as production. **Do not create one from this document.**
- **Derived from current code, not executed:** the evaluation pipeline's `train` and `evaluate` commands would currently refuse this dataset manifest, because the pinned permission register has changed. This is not a substitute for an authenticity check.
- **Do not copy this document into the model directory.** An unexpected file there makes the model refuse to load.

### Outstanding requirements

These are open. This document resolves and authorizes none of them.

1. An owner decision on whether retrospective evidence is acceptable for any later pre-registration.
2. An independent evaluation on fresh data, pre-registered before scoring.
3. A production provenance route that does not rely on a handwritten record.
4. A permission basis adequate for any use beyond non-commercial education, and for any redistribution.
5. An explicit owner decision on model selection and production approval.
6. Separate evidence for any language other than English, and for mixed-sentiment breakdown.

## 9. Sources

| Source | SHA-256 when this document was prepared (Verified) |
|---|---|
| [Run record](../../artifacts/evaluations/xlmr_tv_v1_en_01/run_record.json) | `6672dcec9f280a3a2b1654eff1cbaa7d9d905818972fa21dd552b38930a32a7b` |
| [Training log](../../artifacts/evaluations/xlmr_tv_v1_en_01/training_log.txt) | `bb1d1e7689974e3462eb22961b314d47952628ab301a951b8652a54d3e5cb936` |
| [Model metadata](../../artifacts/evaluations/xlmr_tv_v1_en_01/model/metadata.json) | `8f8ac8cf7abe614dd2aa542a47ee6ffd1b4846f8c489c7cf4727515c107b694c` |
| [Model configuration](../../artifacts/evaluations/xlmr_tv_v1_en_01/model/config.json) | Listed in section 1 |
| [Tokenizer configuration](../../artifacts/evaluations/xlmr_tv_v1_en_01/model/tokenizer_config.json) | Listed in section 1 |
| [Wrapper script](../../scripts/run_xlmr_train_validate.py) | Listed in section 7 |
| [Training loop](../../scripts/run_experiment_xlmr_470.py) | Listed in section 7 |
| [Model loader](../../backend/app/models/loader.py) | `aa804c7692166714cbeccc981fd696f874d3a94219be8ec891e634b8d7d761d5` |

The artifact files are local and may be absent from other copies of the repository.

### How this document was prepared

- No training, evaluation, inference, application code or tests were run.
- The evaluation set, its manifest, the split file and prediction files were not opened or hashed.
- No individual record, label, prediction or comment text was inspected. Local programs read through the run record, including its ID lists, to extract aggregate fields and check hashes. The lists were not displayed or analyzed.
- Metadata, aggregate figures and code were processed by an external AI service (Claude, by Anthropic).
