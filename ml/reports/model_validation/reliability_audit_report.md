# PaySentinel — Phase 2 Model Reliability Audit Report

**Model Audited:** Pre-Transaction XGBoost (`ml/models/pre_transaction/xgboost.joblib`, 10 features)  
**Audit Runtime:** `47.64 s` | **Final RSS Memory:** `226.09 MB`  
**Status:** Not production-ready on PaySim alone; requires chronological retraining, probability calibration, and live-schema verification.

## Natural-Prevalence Test Results (`1,272,524` rows, `0.1291%` fraud)
- **At Default Threshold `0.5`:** Precision=`0.5575`, Recall=`0.9921`, F1=`0.7138`, FP=`1,294`, FN=`13`, FPR=`0.001018`
- **At Val-Optimal Threshold `0.997336`:** Precision=`0.9241`, Recall=`0.8886`, F1=`0.906`, FP=`120`, FN=`183`, FPR=`9.4e-05`
- **Ranking Metrics:** PR-AUC=`0.9651`, ROC-AUC=`0.9996`

## Error Analysis (Audit A)
- Outcome counts: TP=`1,460`, FP=`120`, FN=`183`, TN=`1,270,761`
- Share with `amount_to_balance_ratio >= 0.90`: TP=`97.95%`, FP=`100.0%`, FN=`100.0%`

## Temporal Validation (Audit C)
- Overlap detected across random splits: `True`
- Separate chronological retraining required for true out-of-time evaluation.

## Threshold Stability (Audit D, Validation Only)
- Bootstrap F1-optimal threshold (`B=200`): mean=`0.997082`, std=`0.000701`, 95% CI=`[0.995571, 0.997955]`

## Probability Calibration (Audit E)
- Brier score: `0.000834` (constant-prior baseline: `0.001289`)
- Raw scores are shifted upward by `scale_pos_weight = 773.7481` and must not be interpreted as calibrated real-world probabilities without validation-only calibration.

## Inference Latency (Audit F, Local CPU)
- Model load time: `19.56 ms`
- Single-transaction latency: p50=`4.529 ms`, p95=`7.525 ms`, p99=`12.041 ms`
