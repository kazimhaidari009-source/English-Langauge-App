# Testing Guide

## Backend

The current suite contains 28 API tests, including private answer-key checks, reviewer-token enforcement and server-side attribution, packaged API token enforcement, null-origin preflight denial in the development default, and confirmed practice-data deletion.

```powershell
py -m unittest discover -s backend\tests -v
py -m py_compile backend\main.py backend\services\evaluation.py backend\services\question_service.py backend\content\question_bank.py backend\tests\test_api.py
```

These tests do not constitute a penetration test or code-coverage report.

## Frontend

Requires Node.js 20+ and npm:

```powershell
npm run build
```

No frontend component, accessibility, or Playwright end-to-end suite is currently configured.

## Windows packaging

```powershell
npm run desktop:build
```

The backend executable is built under `.build\backend-release`; Electron Builder writes the installer to `release\`.
Packaging is not clean-machine installation validation. Verify first launch, API communication, data persistence, recovery, microphone behavior, shutdown, upgrade, and uninstall in a clean Windows environment before distribution.
