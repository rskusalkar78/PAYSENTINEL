# Temporal Validation Feasibility Report

- **Current Split Strategy:** Stratified random split (`random_state=42`).
- **Temporal Overlap Detected:** `True` — Train, Validation, and Test all span nearly identical `step` ranges.
- **Proposed Chronological Split:**
  - Train: `step <= 300`
  - Validation: `301 <= step <= 355`
  - Out-of-Time Test: `step > 355`
- **Important Caveat:** Existing models were trained using stratified random splits where earlier and later steps appear in train, validation, and test sets. Evaluating them on a temporal subset would NOT be a valid out-of-time test because later-step rows were already seen in training. Proper out-of-time validation requires a separate chronological retraining experiment.
