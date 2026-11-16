# Graph Report - Centi-v1  (2026-11-16)

## Corpus Check
- Corpus is ~199 words - fits in a single context window. You may not need a graph.

## Summary
- 31 nodes · 47 edges · 5 communities
- Extraction: 68% EXTRACTED · 30% INFERRED · 2% AMBIGUOUS · INFERRED: 14 edges (avg confidence: 0.81)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Multilingual Transformer & Privacy
- CSV Pipeline & Stack
- Transformer Training & Comparison
- Sentiment Label Taxonomy
- TF-IDF Baseline Model

## God Nodes (most connected - your core abstractions)
1. `Centi V1` - 8 edges
2. `Four Sentiment Categories` - 8 edges
3. `Language Scope` - 8 edges
4. `Technology Stack` - 6 edges
5. `XLM-RoBERTa` - 5 edges
6. `Model Comparison` - 4 edges
7. `Logistic Regression` - 4 edges
8. `Model 2: Transformer` - 4 edges
9. `Mixed` - 3 edges
10. `Model 1: Traditional ML` - 3 edges

## Surprising Connections (you probably didn't know these)
- `TF-IDF Vectorization` --conceptually_related_to--> `Language Scope`  [AMBIGUOUS]
  README.md → README.md  _Bridges community 4 → community 0_
- `Four-Class Classification Head` --implements--> `Four Sentiment Categories`  [INFERRED]
  README.md → README.md  _Bridges community 3 → community 2_
- `Logistic Regression` --implements--> `Four Sentiment Categories`  [INFERRED]
  README.md → README.md  _Bridges community 3 → community 4_
- `Centi V1` --references--> `Language Scope`  [EXTRACTED]
  README.md → README.md  _Bridges community 1 → community 0_
- `Centi V1` --references--> `One Overall Sentiment per Comment`  [EXTRACTED]
  README.md → README.md  _Bridges community 1 → community 3_

## Hyperedges (group relationships)
- **CSV-in to CSV-out Classification Pipeline** — readme_csv_ingestion, readme_overall_classification, readme_csv_export [INFERRED 0.85]
- **Shared Evaluation Protocol** — readme_model_1_traditional_ml, readme_model_2_transformer, readme_held_out_test_split, readme_language_scope [EXTRACTED 1.00]

## Communities (5 total, 0 thin omitted)

### Community 0 - "Multilingual Transformer & Privacy"
Cohesion: 0.25
Nodes (8): English, Labelled Dataset and Held-out Test Split, Hugging Face Transformers, Hindi, Language Scope, Russian, Spanish, XLM-RoBERTa

### Community 1 - "CSV Pipeline & Stack"
Cohesion: 0.47
Nodes (6): Centi V1, CSV Export of Results, CSV File Ingestion, Pandas, Python, Technology Stack

### Community 2 - "Transformer Training & Comparison"
Cohesion: 0.33
Nodes (6): Four-Class Classification Head, Fine-tuning, Model 2: Transformer, Model Comparison, PyTorch, Model Training and Evaluation

### Community 3 - "Sentiment Label Taxonomy"
Cohesion: 0.47
Nodes (6): Mixed, Negative, Neutral, One Overall Sentiment per Comment, Positive, Four Sentiment Categories

### Community 4 - "TF-IDF Baseline Model"
Cohesion: 0.67
Nodes (4): Logistic Regression, Model 1: Traditional ML, Scikit-learn, TF-IDF Vectorization

## Ambiguous Edges - Review These
- `TF-IDF Vectorization` → `Language Scope`  [AMBIGUOUS]
  README.md · relation: conceptually_related_to

## Knowledge Gaps
- **6 isolated node(s):** `Neutral`, `English`, `Hindi`, `Spanish`, `Russian` (+1 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 6 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Centi V1` connect `CSV Pipeline & Stack` to `Multilingual Transformer & Privacy`, `Transformer Training & Comparison`, `Sentiment Label Taxonomy`?**
  _High betweenness centrality (0.424) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `Four Sentiment Categories` (e.g. with `Four-Class Classification Head` and `Logistic Regression`) actually correct?**
  _`Four Sentiment Categories` has 2 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Neutral`, `English`, `Hindi` to the rest of the system?**
  _6 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Why does `Language Scope` connect `Multilingual Transformer & Privacy` to `CSV Pipeline & Stack`, `TF-IDF Baseline Model`?**
  _High betweenness centrality (0.307) - this node is a cross-community bridge._
- **Are the 2 inferred relationships involving `Language Scope` (e.g. with `Labelled Dataset and Held-out Test Split` and `XLM-RoBERTa`) actually correct?**
  _`Language Scope` has 2 INFERRED edges - model-reasoned connections that need verification._
- **Why does `Four Sentiment Categories` connect `Sentiment Label Taxonomy` to `CSV Pipeline & Stack`, `Transformer Training & Comparison`, `TF-IDF Baseline Model`?**
  _High betweenness centrality (0.300) - this node is a cross-community bridge._

### Low-confidence Hints
_AMBIGUOUS edges — the extractor was unsure. Verify before acting on these._

- **What is the exact relationship between `TF-IDF Vectorization` and `Language Scope`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._