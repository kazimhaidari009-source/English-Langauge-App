# Clearpath English Architecture

## Runtime and trust boundaries

- React/TypeScript/Vite renders the learner and reviewer screens.
- Electron launches the packaged FastAPI executable on `127.0.0.1:8000` and stores application data under the user's app-data directory.
- FastAPI persists the question bank and learner activity in SQLite.
- SQLite initialization/seed logic is currently inline and has limited schema-migration support.

Packaged Electron generates a fresh random API capability token at startup, passes it only to the backend process, and requires it for `/api/*` requests. The isolated preload offers a main-frame-only IPC function; the React API wrapper adds the token in an Authorization header. CORS permits the packaged `null` origin only because the renderer uses `file:`; an unauthenticated `null`-origin request is rejected. Electron uses context isolation, sandboxing, disabled Node integration, a restrictive content-security policy, and blocks renderer navigation away from the app URL.

Standalone development runs without the desktop capability token and is intended only for a trusted local developer on loopback. Development CORS defaults to the Vite localhost origins, not `null`. Do not bind the API to a network interface or expose it to untrusted clients.

## Backend components

- `backend/main.py`: FastAPI contracts, provider calls, persistence orchestration, diagnostics, plans, review, sessions, and privacy deletion.
- `backend/content/question_bank.py`: deterministic generation of 1,000 original practice records.
- `backend/services/question_service.py`: SQLite table creation/indexes, bank seeding, structural report, review snapshots.
- `backend/services/evaluation.py`: deterministic objective-answer normalization/alignment and scoring.

There is not yet a standalone versioned assessment catalogue or a dedicated repository/domain layer. Main route contracts are inventoried in `API_DOCUMENTATION.md`.

## Data and evaluation

SQLite stores profile, activity, writing, speaking, tutor, question, review/version, mock, diagnostic, mistake, plan, blueprint, and audio-metadata records. See `DATABASE_SCHEMA.md`. The schema is created/adjusted on startup; there is no general migration framework.

Question public serializers remove answer keys and accepted answers. Reviewer detail is separately protected by `CLEARPATH_REVIEWER_TOKEN`; reviewer names come from server configuration, not request payloads. Audio metadata writes use the same reviewer dependency. The packaged Electron capability is separate from editorial authorization.

Objective answer scoring is deterministic for implemented formats. Writing uses a configured local/hosted model when requested, otherwise limited rules. Speaking can use opt-in browser transcription/timing signals and separately consented Azure Speech assessment. No human benchmark supports official DET/CEFR equivalence.

## External data processing

Text goes to the configured language-model endpoint only when the provider is enabled. Azure receives audio only after the learner selects the explicit cloud-assessment option. Browser speech recognition may use its browser's recognition service after opt-in. The app stores local activity and recording data. See `PRIVACY_AND_SECURITY.md`.
