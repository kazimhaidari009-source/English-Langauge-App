# Clearpath English Upgrade Plan

## Audit baseline

The current application is React 18/TypeScript/Vite, Electron, FastAPI, and SQLite. The main backend is `backend/main.py`; question generation, persistence, and deterministic evaluation have small service modules. The frontend is a single `src/App.tsx` application. The question bank is generated at startup and contains 1,000 structurally validated original records; the generator's validation is not human linguistic review.

The codebase does contain diagnostic, mistake, revision, plan, blueprint, review-history, question-version, and audio-metadata tables/routes. Their presence does not mean all are end-to-end products. The diagnostic only samples reading/listening; the mistake notebook is not automatically populated from every learner error; revision/plan UI and persistence are partial; blueprints do not orchestrate a test; audio records are metadata only.

## P0 — Trust and safe operation (current tranche)

- Keep answer keys out of learner API representations.
- Protect reviewer-only question detail, lifecycle decisions, review history, and audio metadata mutation with a server-configured reviewer credential; do not accept caller-asserted reviewer identity.
- Protect packaged Electron API requests with a random per-launch capability token. Keep the token out of the DOM and expose it only through the isolated main-frame preload bridge.
- Remove `null` from ordinary development CORS defaults. Packaged `file:` requests still use `null`, but are protected by the per-launch token.
- Require an explicit phrase for destructive practice-data deletion.
- Keep claims honest: generated-content checks are structural, provider scores are formative, and no DET/CEFR conversion is validated.

## P1 — Complete existing workflows

1. Add end-to-end UI/API tests for reviewer decisions, deletion, diagnostics, review scheduling, and session recovery.
2. Connect incorrect answers and writing/speaking findings to the mistake store only when the evidence supports an error category.
3. Add learner-facing revision grading and plan completion/rescheduling.
4. Make mock-session recovery and timing visible and reliable.
5. Add content authoring/revision operations with transactional version increments and restore tests.

## P2 — Assessment and content quality

1. Build a versioned task catalogue with separate current public DET-inspired, legacy, and general-English profiles.
2. Verify task-format descriptions against official public DET sources and record source/access date per profile; do not represent practice types as permanent official formats.
3. Audit the existing 1,000 records for linguistic quality, answer-key validity, repetition, media rights, and difficulty. Human review must be independent of automated validation.
4. Collect privacy-appropriate item-response data before publishing item statistics. Do not label items calibrated without sufficient data.
5. Create complete multi-stage tasks and persistence contracts before adding more content.

## P3 — Validated assessment and richer product

- Establish consented, anonymized, human-rated writing/speaking benchmarks before evaluating model agreement or surfacing numerical proficiency claims.
- Build managed audio storage only with documented rights, integrity checks, lifecycle, and deletion.
- Add the vocabulary/grammar curriculum, guided tutor records, accessible analytics, and useful goals after the core learning loops are complete.
- Perform WCAG 2.2 AA and clean Windows installer validation; report actual results and coverage.

See `NEXT_LEVEL_ROADMAP.md` and `TECHNICAL_DEBT.md` for scoped follow-up and blockers.
