# ReviveAI Model Evaluation & Multi-Seed Experiment Report

**Evaluated on:** Held-out Test Set (6000 action-conditioned samples)
**Model Version:** `2.1.0` | **Dataset Version:** `synthetic_v2` | **Feature Version:** `v2.0`

## 1. Model Baseline Comparison

| Model Architecture | ROC-AUC | PR-AUC | Brier Loss | Precision | Recall | F1-Score |
| --- | --- | --- | --- | --- | --- | --- |
| Simple Baseline (Class Prior) | `0.5` | `0.775` | `0.2476` | `0.55` | `1.0` | `0.7097` |
| Logistic Regression (Uncalibrated) | `0.7276` | `0.7522` | `0.2007` | `0.6432` | `0.9091` | `0.7534` |
| Calibrated Logistic Regression (Production) | `0.7275` | `0.7521` | `0.2007` | `0.6429` | `0.9091` | `0.7532` |

## 2. Probability Calibration Reliability Table

| Predicted Probability Bin | Empirical Observed Recovery Rate |
| --- | --- |
| 0.074 | 0.071 |
| 0.313 | 0.339 |
| 0.546 | 0.541 |
| 0.660 | 0.643 |
| 0.863 | 0.855 |

## 3. Confusion Matrix (Production Model)

- True Negatives (TN): 1034
- False Positives (FP): 1666
- False Negatives (FN): 300
- True Positives (TP): 3000

## 4. Multi-Seed Controlled Experiment (5 Runs)

- **Mean Recovery Improvement**: `+23.0 percentage points absolute improvement`
- **Std Dev**: `±5.55 pp`
- **Improvement Range**: `16.0 pp` to `30.0 pp`
- **Mean Incremental ₹ Recovered**: `₹59,382.77`

| Run (Seed) | Control Rate | AI Rate | Improvement (pp) | Incremental ₹ |
| --- | --- | --- | --- | --- |
| Seed 1 | 26.0% | 56.0% | +30.0 pp | ₹86,523.86 |
| Seed 2 | 23.0% | 42.0% | +19.0 pp | ₹22,302.80 |
| Seed 3 | 27.0% | 43.0% | +16.0 pp | ₹63,629.38 |
| Seed 4 | 28.0% | 49.0% | +21.0 pp | ₹61,660.39 |
| Seed 5 | 20.0% | 49.0% | +29.0 pp | ₹62,797.42 |
