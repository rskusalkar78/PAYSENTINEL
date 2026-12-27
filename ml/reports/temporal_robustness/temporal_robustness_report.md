# PaySentinel — Phase 3.1 Temporal Feature Robustness Report

**Total Runtime:** `203.69 s` | **Final RSS:** `241.61 MB`

> Steps `400–743` (`606,500` rows, `3,752` fraud, `0.6186%`) are a previously consumed development benchmark, NOT an untouched final test set.

| Variant | Features | PR-AUC (Raw) | ROC-AUC (Raw) | F1 (Raw Opt) | FP / FN (Raw) | Brier (Raw) | ECE (Raw) | Latency p50 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `baseline_with_step` | `9` | `0.9665` | `0.9998` | `0.85` | `128` / `884` | `0.000921` | `0.00047` | `2.763 ms` |
| `no_step` | `8` | `0.9726` | `0.9998` | `0.8448` | `88` / `944` | `0.002593` | `0.005614` | `2.662 ms` |
| `cyclical_time` | `10` | `0.9774` | `0.9999` | `0.8665` | `87` / `817` | `0.001942` | `0.002474` | `2.97 ms` |