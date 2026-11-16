# Centi V1

Centi V1 is a multilingual sentiment classification system that classifies comments into four overall sentiment categories.

## Sentiment Categories

- Positive
- Negative
- Neutral
- Mixed

A mixed label represents a comment containing meaningful positive and negative opinions.

## Initial Project Scope

The initial version focuses on:

1. CSV file ingestion.
2. One overall sentiment classification per comment.
3. Four-class sentiment prediction.
4. CSV export of classified results.
5. Model training and evaluation.

## Model Comparison

Two approaches will be evaluated:

### Model 1: Traditional Machine Learning
- TF-IDF text vectorization
- Logistic Regression classifier

### Model 2: Transformer-based Deep Learning
- XLM-RoBERTa
- Four-class classification head
- Fine-tuning for sentiment classification

Both models will be evaluated using the same labelled dataset and held-out test split.

## Initial Language Scope

- English
- Hindi
- Spanish
- Russian

Performance will be evaluated separately across languages.

## Technology Stack

- Python
- Pandas
- Scikit-learn
- PyTorch
- Hugging Face Transformers

## Project Status

Initial development and environment setup.

## Privacy

Real customer data must not be sent to external model providers. Dataset files, model weights, credentials and local environments are excluded from the Git repository.
