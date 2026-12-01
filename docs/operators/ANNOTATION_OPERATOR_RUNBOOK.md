# Annotation Operator Runbook — Hajar Heritage Surveyor

## Workflow
1. Generate or refresh chips from approved imagery.
2. Bootstrap candidate labels from vetted site manifests.
3. Review bootstrap labels before treating them as trainable positives.
4. Apply the annotation guide consistently.
5. Capture review decisions and hard-negative reasons.
6. Export a versioned dataset with manifest, split assignments, and QA checks.

## Minimum operator outputs
- reviewed labels
- hard-negative decisions
- split assignments
- dataset manifest
- review log
- QA checklist completion

## Practical rule
Do not treat rough coordinates alone as model-ready truth. Labels become trustworthy only after imagery review, QA, and provenance capture.
