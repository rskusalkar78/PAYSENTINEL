# PaySentinel — Phase 3 Chronological Experiment Report

**Total Runtime:** `139.46 s` | **Final RSS:** `367.95 MB`

## Chronological Split Summary
- **Train (`step <= 300`):** `4,073,650` rows, `3,401` fraud (`0.0835%`)
- **Val Calibration (`301–350`):** `870,265` rows, `500` fraud (`0.0575%`)
- **Val Threshold (`351–399`):** `812,205` rows, `560` fraud (`0.0689%`)
- **Out-of-Time Test (`step > 399`):** `606,500` rows, `3,752` fraud (`0.6186%`)

## Out-of-Time Test Summary
- **Experiment A (`pre_transaction`, 10 features):** best calibrator=`isotonic`, PR-AUC=`0.9646`, ROC-AUC=`0.9957`, F1=`0.8293`, Brier=`0.001347`
- **Experiment B (`without_oldbalanceDest`, 9 features):** best calibrator=`isotonic`, PR-AUC=`0.9636`, ROC-AUC=`0.9997`, F1=`0.8467`, Brier=`0.00152`
- **Random-Split Baseline Reference:** PR-AUC=`0.9651`, ROC-AUC=`0.9996`, F1=`0.9060` (non-chronological overlap).

## Limitations
- PaySim exhibits strong late-step volume collapse causing a ~7.4x prevalence jump from train (`0.0835%`) to OOT test (`0.619%`).
- Do **not** claim production readiness based on PaySim alone.
