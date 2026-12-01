# Review Playbook — Hajar Heritage Surveyor

## Decisions
Use one of four outcomes per reviewed detection:
- `confirmed`
- `dismissed`
- `needs_survey`
- `needs_adjudication`

## Required review notes
Each non-trivial review should capture:
- why it looks archaeological or not
- main confuser / alternative explanation
- whether it should enter training
- whether field follow-up is needed

## Decision guidance
### Confirmed
Use when the morphology and context are both strong enough to support inclusion in training.

### Dismissed
Use when the target is better explained by geology, modern structure, agriculture, drainage, or imagery artifact.
Dismissed detections are valuable hard negatives if the chip is otherwise clean.

### Needs survey
Use when the signal is interesting but imagery alone is insufficient.
Do not force these into gold training labels.

### Needs adjudication
Use when reviewers disagree or a class assignment remains materially uncertain.

## Review output contract
Reviewed exports should preserve:
- `detection_id`
- `chip_id`
- `predicted_class`
- `reviewer_decision`
- `reviewer_class` (if changed)
- `bbox_pixels`
- `lat/lng`
- `notes`
- `hard_negative_reason` when dismissed

## Active-learning rule
Only reviewed outputs with enough structure to regenerate YOLO labels should feed back into training.
