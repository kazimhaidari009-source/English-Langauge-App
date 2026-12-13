# Privacy and Security

## Local data and provider processing

SQLite data and speaking recordings are stored locally under the app data directory (or development `backend/data`). A configured writing/tutor model receives the submitted text and selected recent learner context. Azure Speech receives audio only after the separate opt-in cloud-assessment choice. Browser speech recognition is opt-in and may send audio to the browser provider. Review provider privacy terms.

## Authorization boundaries

- The packaged desktop backend is bound to loopback and requires a cryptographically random, per-launch bearer capability for every `/api/*` call. Electron supplies it via an isolated preload IPC bridge; navigation is restricted to the app renderer.
- The packaged app's `null` origin is allowed for `file:` loading, but a `null` origin without the per-launch token cannot read or mutate the API.
- Development CORS allows the configured Vite localhost origins by default and no longer includes `null`. Development is trusted-local only; do not bind it to a public/network interface.
- Question reviewer detail, review decisions/history, and audio-asset metadata writes require `CLEARPATH_REVIEWER_TOKEN`. The stored audit identity is `CLEARPATH_REVIEWER_NAME`, configured server-side; caller-provided identity is ignored.
- The reviewer token is a single local credential, not multi-user authentication or role-based access control. Use a strong random value, keep it only in the local `.env`, and restart the API after changing it. Never commit or put it in Vite variables.

Generate a secret for local use, for example:

```powershell
py -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set `CLEARPATH_REVIEWER_TOKEN` and `CLEARPATH_REVIEWER_NAME` in `backend/.env` for development or `%APPDATA%\Clearpath English\.env` for the installed app. The reviewer screen keeps the supplied token only in component memory.

## Deletion

`DELETE /api/privacy/practice-data` removes practice submissions, activity answers, assessments, recordings, tutor messages, mock sessions/responses, mistakes, study plans, diagnostics, and associated recording files. The endpoint requires an explicit confirmation payload and, in packaged Electron, the per-launch capability token. Profile, question bank, lifecycle, and backups are preserved. Deletion does not yet include a complete backup-retention/secure-erasure policy.

## Remaining limitations

- Learner endpoints have no accounts or user-level authentication; this is a single-user local desktop product, not safe as a shared hosted service.
- The reviewer credential is one shared local token, with no expiry, rotation UI, per-user roles, or reviewer assignment.
- `file:` renderer requests necessarily have origin `null`; packaged request authentication mitigates access, but the Electron/API integration has not received a clean-machine penetration test.
- Development API requests have no desktop token; run only on loopback with trusted local code.
- File upload validation/storage lifecycle and provider cost/rate controls need additional work.
- No complete dependency, accessibility, concurrency, or external security audit is claimed.
