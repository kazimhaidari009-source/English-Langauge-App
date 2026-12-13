# Clearpath English Feature Coverage

Status reflects source inspection and the tests available on 2026-11-22. “Implemented” does not imply psychometric or editorial validation.

| Capability | Status | Verified behavior and remaining boundary |
|---|---|---|
| Original question bank | Partially implemented | 1,000 generated records are seeded and structurally checked. They are not independently human-reviewed; prompt similarity checks are exact/normalized rather than semantic. |
| Public answer-key protection | Implemented and tested | Learner question payloads omit answer keys, accepted answers, and distractor explanations. The protected reviewer detail route can expose them only with reviewer authorization. |
| Objective question evaluation | Implemented but insufficiently tested | Backend evaluation covers the supported objective structures and persists practice statistics. Coverage is not equivalent to validation of every item/key. |
| Practice/mock sessions | Partially implemented | Session state and responses persist; mock mode withholds immediate answer feedback. There is no complete learner-facing restart/resume/timer workflow. |
| Question lifecycle/review | Partially implemented | Review history and snapshots exist. Mutation and private reviewer detail now require a configured token; there is no user/role directory, reviewer assignment, independent approval workflow, or content editing/version restore UI. |
| Reading practice | Partially implemented | Original objective activities, questions, diagnostics, and mock items exist. A versioned task catalogue and complete current-format multi-stage workflows are absent. |
| Listening practice | Partially implemented | Objective listening evaluation and browser TTS fallback exist. No managed/licensed audio delivery service or upload recovery is implemented. |
| Writing laboratory | Partially implemented | Provider-backed feedback and limited deterministic corrections persist. There is no human-rated benchmark, validated score scale, or complete timed/interactive workflow. |
| Speaking laboratory | Partially implemented | Recording, optional transcription/timing signals, and optional Azure assessment exist. Azure output has no reported human benchmark; transcript alone is not used as pronunciation evidence. |
| Diagnostics | Partially implemented | API and UI persist an indicative reading/listening diagnostic. It does not assess writing/speaking or provide a validated proficiency estimate; comparison UX is limited. |
| Mistake notebook | Partially implemented | Records can be stored, listed, and reviewed. Ordinary answers and writing feedback are not comprehensively auto-classified into the notebook. |
| Spaced revision | Partially implemented | Due dates and a transparent interval update are persisted. The revision screen is primarily a due-item display; it lacks a full review/grade experience for every supported error type. |
| Study plans | Partially implemented | The API creates persisted weekly plans using user-selected settings. Automatic plan adjustment from new evidence and detailed completion tracking are absent. |
| Test blueprints | API-only implementation | Versioned blueprint records are listed and seeded. They do not yet orchestrate a full timed test experience. |
| Audio asset metadata | API-only implementation | Metadata can be listed; registered assets require reviewer authorization and remain review-required. There is no file storage, integrity, rights verification, or delivery pipeline. |
| Learner analytics/dashboard | Partially implemented | Recorded activity is surfaced with no fabricated DET estimate. The learner model is not a calibrated proficiency model and evidence coverage is uneven across skills. |
| AI tutor | Partially implemented | Offline rule-based guidance and optional configured language-model responses exist. Tutor evidence, rate/cost controls, and structured lesson outcomes are limited. |
| Vocabulary centre / grammar academy | Not implemented | No structured standalone curriculum or learner vocabulary collections. |
| Privacy deletion | Implemented but insufficiently tested | The deletion route removes listed local practice records and recordings, requires an explicit confirmation payload, and is protected by the packaged-app capability token. Backups and profile/question content are preserved. |
| Packaged desktop API boundary | Implemented but insufficiently tested | Electron creates a per-launch API token, exposes it only to the main frame through preload IPC, and the backend requires it for API requests. No clean-machine penetration or installer test was run in this audit. |
| Reviewer authorization | Partially implemented | One server-configured reviewer token/name is checked on review detail/mutation, history, and audio registration. This is not multi-user RBAC and requires local secret management. |
| Frontend tests | Not implemented | No React component test suite was found. |
| End-to-end/accessibility/security automation | Not implemented | No Playwright workflow, WCAG audit, or coverage report was found. |
| Official DET/CEFR score conversion | Not implemented | No conversion or score prediction is claimed. |

## End-to-end integration notes

- **Review:** reviewer queue → reviewer credential → protected question-detail request (including the private key) → server-identified decision → SQLite lifecycle/history/version updates. This is now tested at the API boundary, but assignment/editorial review and browser/Electron workflow tests remain absent.
- **Privacy deletion:** settings confirmation → authenticated packaged API request plus exact confirmation payload → SQLite deletion and local recording-file cleanup → dashboard refresh. The UI/API path is implemented; deletion failure and filesystem edge cases are not comprehensively tested.
- **Diagnostic, notebook, revision, plan, blueprint, audio metadata:** APIs and selected screens exist, but these are not complete integrated learning workflows. See `NEXT_LEVEL_ROADMAP.md`.
