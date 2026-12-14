# ReviveAI — Model Evaluation & Experimentation Methodology

This document outlines the machine learning architecture, payment-grouped dataset splitting, probability calibration, and experimental evaluation methodology for ReviveAI.

> **Methodological Disclaimer**: All training data, ground-truth outcomes, and experimental evaluations described herein are generated using a controlled synthetic simulation framework with deterministic seeds. These results demonstrate algorithmic correctness, internal consistency, and closed-loop behavior in a simulated environment; they are **not a claim of production causal lift** on unobserved live merchant transactions.

---

## 1. Action-Conditioned Dataset Generation & Group Split

- **Base Population**: 5,000 unique failed payment instances (`payment_group_id = 0..4999`) expanded across 6 candidate recovery actions = **30,000 action-conditioned samples**.
- **Leakage-Free Splitting**: Split strictly by `payment_group_id` via `GroupShuffleSplit(test_size=0.20, random_state=42)` — 4,000 payments (24,000 rows) in train, 1,000 payments (6,000 rows) in held-out test. Zero underlying payments appear in both sets.
- **Action-Conditioned Features**: Numeric transaction/history features, categorical context (`payment_method`, `bank`, `failure_category`, `merchant_category`, `action`), and explicit action-context interactions (`failure_action_pair`, `bank_degraded_x_retry`, `high_amount_x_escalate`, `retry_count_x_retry`).

---

## 2. Model Architecture & Baselines

All baseline models are fit strictly on the training split and evaluated on the identical held-out test split (6,000 samples):

| Model Architecture | ROC-AUC | PR-AUC | Brier Loss | Precision | Recall | F1-Score |
|---|---|---|---|---|---|---|
| **Simple Baseline (Class Prior)** | `0.5000` | `0.7750` | `0.2476` | `0.5500` | `1.0000` | `0.7097` |
| **Logistic Regression (Uncalibrated)** | `0.7276` | `0.7522` | `0.2007` | `0.6432` | `0.9091` | `0.7534` |
| **Calibrated Logistic Regression (Production)** | `0.7275` | `0.7521` | `0.2007` | `0.6429` | `0.9091` | `0.7532` |

When trained artifacts (`ml/models/model.pkl`, `feature_pipeline.pkl`) are unavailable or schema-incompatible, `RecoveryPredictor` explicitly identifies predictions as `fallback_heuristic` and never labels them as trained ML.

---

## 3. Probability Calibration Analysis

Because predicted probabilities directly drive Expected Value calculations ($\text{EV} = P(\text{recovery} \mid \mathbf{x}, a) \times \text{Amount} - \text{Cost}$), calibration reliability is evaluated across 5 probability bins:

| Predicted Probability Bin | Empirical Observed Recovery Rate |
|---|---|
| `0.074` | `0.071` |
| `0.313` | `0.339` |
| `0.546` | `0.541` |
| `0.660` | `0.643` |
| `0.863` | `0.855` |

---

## 4. Multi-Seed Paired Controlled Experiment

To avoid single-seed variance, the paired Control vs. ReviveAI simulation was executed across 5 independent seeds (`seeds 1..5`, 100 identical cases per run evaluated under both arms):

- **Control Strategy**: Naive static gateway retry (`₹0.50` per case).
- **ReviveAI Strategy**: Diagnosis $\to$ Calibrated ML $\to$ EV selection $\to$ Deterministic Policy Guardrails $\to$ Simulated Verification.
- **Mean Recovery Improvement**: **+23.0 percentage points** (`±5.55 pp`, range `16.0 pp` to `30.0 pp`)
- **Mean Incremental ₹ Recovered**: **₹59,382.77**

| Run (Seed) | Control Rate | AI Rate | Improvement (pp) | Incremental ₹ Recovered |
|---|---|---|---|---|
| **Seed 1** | 26.0% | 56.0% | +30.0 pp | ₹86,523.86 |
| **Seed 2** | 23.0% | 42.0% | +19.0 pp | ₹22,302.80 |
| **Seed 3** | 27.0% | 43.0% | +16.0 pp | ₹63,629.38 |
| **Seed 4** | 28.0% | 49.0% | +21.0 pp | ₹61,660.39 |
| **Seed 5** | 20.0% | 49.0% | +29.0 pp | ₹62,797.42 |

---

## 5. Artifact Provenance

- **Model Artifact**: `ml/models/model.pkl`
- **Feature Pipeline Artifact**: `ml/models/feature_pipeline.pkl`
- **Model Version**: `2.1.0` | **Dataset Version**: `synthetic_v2` | **Feature Version**: `v2.0`
- **Evaluation Outputs**: `ml/evaluation/results.json`, `ml/evaluation/model_metrics.json`, `ml/evaluation/multi_seed_experiment.json`, `ml/evaluation/report.md`
