# Technical Debt

Priorities are based on current source inspection; this list is not a security certification.

## P0 — Deployment and trust

- Reviewer authentication is a single shared server token, not per-user identity, roles, expiry, rotation, or independent approval. Keep the reviewer workspace local-only.
- Development mode has no desktop capability token and must stay loopback/trusted-local. The Electron desktop token/CORS path needs packaged integration and clean-machine verification.
- Data deletion preserves backups and is not secure-erasure/retention management.
- Audio uploads require broader MIME/codec/content validation, storage limits, temporary-file cleanup, recovery, and privacy lifecycle tests.

## P1 — Assessment/content reliability

- The 1,000-item bank is template-generated; content validation is structural and normalized-duplicate-only.
- There is no versioned assessment task catalogue or verified current/legacy examination profile.
- `quality_report`'s “passing” means limited technical checks, not editorial or psychometric quality.
- There is no secure question editing/revision/restore workflow; version snapshots do not provide full content lifecycle operations.
- Objective evaluation needs broader item/key tests; no item response data are sufficient for calibration.
- Writing/speaking numeric provider outputs have no independent human benchmark or validated score mapping.

## P1 — Learning workflow integration

- The learner model is thin and mostly objective-task statistics; it does not unify reliable evidence for all four skills.
- Diagnostics assess only selected reading/listening items.
- Mistakes are not automatically captured/classified across every error path.
- Revision scheduling has a simple interval update and the UI does not provide a complete review/grade experience.
- Study plans are not robustly rescheduled from new performance and completion.
- Test blueprints are records, not orchestration of timed dependent tasks; session recovery is not complete in the UI.
- Audio assets are metadata only; no central media storage/delivery service exists.

## P2 — Architecture and engineering quality

- FastAPI routes and domain logic remain concentrated in `backend/main.py`; schema creation is inline without a migration framework.
- React UI remains a large `src/App.tsx`; reusable page/API layers and component tests are limited.
- No frontend unit, E2E, automated accessibility, meaningful coverage, or broad performance suite exists.
- API contracts lack consistent response/error models, versioning, and full pagination conventions.
- Electron installer packaging has not been validated on a clean Windows machine for install, upgrade, startup, persistence, audio, shutdown, and uninstall.
- No general provider rate limiting, usage/cost monitoring, or retries/circuit-breaker policy is evidenced.

Do not address these by adding synthetic content, speculative ML, or unsupported proficiency estimates. Prioritize a verified user workflow and focused tests per change.
