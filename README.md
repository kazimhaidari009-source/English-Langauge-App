# Clearpath English

A personalized English-learning desktop application focused on the Duolingo English Test (DET). It combines skill practice, a 14-day study plan, learning history, writing feedback, and a Windows desktop interface.

> **Important:** Clearpath is an independent practice tool. Practice rubrics are not DET score estimates and do not predict or guarantee an official result. Without the local API, the dashboard shows no scores rather than sample results.

## Original practice bank

The backend contains exactly 1,000 generated original DET-style practice items across the configured reading, listening, writing and speaking allocation. All entries have structural validation and are marked as `automatically_validated`; human-reviewed approval remains a separate lifecycle state. The app does not claim independently human-reviewed quality or official DET equivalence for any item. Normal lifecycle transitions support `draft`, `automatically_validated`, `awaiting_human_review`, `approved`, `rejected`, and `retired`.

## What works today

- React + TypeScript desktop interface with navigation for Writing, Speaking, Reading, Listening, DET practice, a study plan, progress, and a tutor.
- FastAPI backend (see `backend/`) for persisted learner data and activity results.
- SQLite persistence for practice history and profile data.
- Optional generative tutoring and writing review through a local Ollama model or an OpenAI-compatible provider. Offline mode retains limited, explicitly unscored correction rules and topic-specific tutor guidance.
- Microphone recording with optional browser speech recognition, transcript-based timing and practice signals, and read-aloud word matching. Recognition availability depends on the browser and may send audio to its own recognition provider; it runs only after you opt in.
- Optional Azure Speech pronunciation assessment with word-level results and phoneme-level feedback for read-aloud responses. Cloud assessment is separately opt-in and requires your Azure key, region, network access, and may incur charges.
- Persistent speaking recordings and feedback are stored locally.
- Windows installer packaging through Electron Builder.
- Packaged Electron requests use a per-launch local API token; editorial review changes require a separate server-configured reviewer token.

Generative AI can run locally with Ollama and a locally downloaded model, without a hosted API key; hosted providers need their own credentials. Azure pronunciation assessment requires an Azure Speech subscription. Transcript-only and offline correction signals are unscored. AI and speech-provider practice results are not official, calibrated DET results. The application cannot issue or guarantee an official DET score.

## Project layout

```text
backend/             FastAPI service, SQLite persistence, and backend tests
electron/            Electron main process and isolated preload
src/                 React + TypeScript application
package.json         Frontend, development, and Windows packaging scripts
```

## Requirements

- Windows 10/11, 64-bit
- Node.js 20 or later (includes npm)
- Python 3.10 or later

## Install and run

1. Install Node.js and Python if they are not already installed.
2. From the project folder, install frontend dependencies:

   ```powershell
   npm install
   ```

3. Install backend dependencies and configure the service:

   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\build-requirements.txt
   Copy-Item backend\.env.example backend\.env
   ```

4. Start the API (in its own PowerShell window):

   ```powershell
   .\.venv\Scripts\Activate.ps1
   uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
   ```

5. In another window, run the web version with hot reload:

   ```powershell
   npm run dev
   ```

   Or open the desktop window during development:

   ```powershell
   npm run desktop
   ```

The backend API documentation is available at `http://127.0.0.1:8000/docs`. Data is stored locally in SQLite; consult `backend/` for the database path and API configuration.

## Configuration and integrations

The app works in offline mode. For the installed desktop app, put provider settings in `%APPDATA%\\Clearpath English\\.env`; for development, use `backend/.env`. Keep secrets out of React, Vite variables, and committed source.

- **Local generative AI (no API key):** Install [Ollama](https://ollama.com/download), then run `ollama pull qwen3:8b`. In the app `.env`, set `LANGUAGE_MODEL_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://127.0.0.1:11434/v1`, and `OLLAMA_MODEL=qwen3:8b`. Keep Ollama running while using AI tutoring/writing review. Model quality and hardware requirements vary.
- **Hosted generative AI:** Set `LANGUAGE_MODEL_PROVIDER=openai_compatible`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL` for a compatible provider. With the default `LANGUAGE_MODEL_PROVIDER=auto`, a configured `OPENAI_API_KEY` selects the hosted provider; without it the app stays offline. Writing and tutor text is sent to the configured endpoint.
- **Pronunciation assessment:** Create an Azure Speech resource and set `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION` in the app `.env`. Installers need the Azure Speech dependency packaged into the backend; rebuild the app after installing it. Tick the separate cloud-assessment consent box in Speaking. Azure receives recordings only for that explicit option. Read-aloud mode supplies a reference passage and can produce word/phoneme details; open-response mode has no reference text and cannot provide reference-based phoneme corrections. Azure model results are practice feedback, not validated accent judgments, certified assessments, or DET results. See [Microsoft's pronunciation assessment documentation](https://learn.microsoft.com/azure/ai-services/speech-service/how-to-pronunciation-assessment).
- **Transcription:** Browser speech recognition is independent of Azure scoring and may send audio to its browser provider. It is optional; users can leave it off.
- **Content review:** Reviewer mutations are disabled until `CLEARPATH_REVIEWER_TOKEN` is configured. For development, set it in `backend/.env`; for the installed desktop app, set it in `%APPDATA%\Clearpath English\.env`, configure `CLEARPATH_REVIEWER_NAME`, and restart the API. The reviewer page does not persist the entered token.
- **DET:** Clearpath is not an official or licensed DET simulator. No DET score is estimated because the app's custom practice tasks are not calibrated against official test data. Only official DET results can provide official scores.

## Project documentation

- [Upgrade plan](UPGRADE_PLAN.md)
- [Architecture](ARCHITECTURE.md)
- [Feature coverage](FEATURE_COVERAGE.md)
- [API documentation](API_DOCUMENTATION.md)
- [Database schema](DATABASE_SCHEMA.md)
- [Privacy and security](PRIVACY_AND_SECURITY.md)
- [Testing guide](TESTING_GUIDE.md)
- [Assessment validation status](ASSESSMENT_VALIDATION.md)
- [Content quality guide](CONTENT_QUALITY_GUIDE.md)
- [AI evaluation guide](AI_EVALUATION_GUIDE.md)
- [Next-level roadmap](NEXT_LEVEL_ROADMAP.md)
- [Technical debt](TECHNICAL_DEBT.md)

## Testing

Backend tests:

```powershell
py -m unittest discover -s backend\tests -v
```

Frontend type-check and production build:

```powershell
npm run build
```

## Build the Windows installer

On Windows, with frontend dependencies installed:

```powershell
npm run desktop:build
```

The NSIS installer is written to `release/`. Electron Builder packages the Electron runtime installed by npm, avoiding a second runtime download during packaging. The build first bundles the local FastAPI service with PyInstaller, then includes it in the NSIS installer. On first launch the desktop app starts that service itself. Database files, recordings, logs, and optional model configuration are stored under `%APPDATA%\\Clearpath English\\`; to configure a model, create `%APPDATA%\\Clearpath English\\.env` using `backend/.env.example` as a template. Protect those files. Code signing and update management still need release-specific setup.

## Privacy and limitations

Learning history, transcripts, and recordings are stored in the local SQLite database and app-data folder. A configured AI provider receives the text sent for feedback; opt-in browser speech recognition may send audio to its own service. Review third-party privacy terms before using those optional services. The deletion action requires confirmation and removes local practice data while preserving the profile/question bank. Speaking scores are provider/practice signals, not validated DET ratings. An official DET result must come from the test provider. See [Privacy and security](PRIVACY_AND_SECURITY.md) for the local-only security boundaries and limits.
