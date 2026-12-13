# Clearpath API

The API is a local FastAPI service backed by SQLite. On first startup it creates a learner profile and a 14-day plan anchored to the launch date. It does **not** invent a DET score or populate the learner history with fake results.

## Run

From the project root:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\build-requirements.txt
Copy-Item backend\.env.example backend\.env
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

OpenAPI docs: `http://127.0.0.1:8000/docs`.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Service, offline features, and optional-model status |
| GET, PUT | `/api/profile` | Persistent proficiency, target, exam date |
| GET | `/api/dashboard` | Profile, skill practice scores, recorded trend, recent history and next-step priorities |
| GET | `/api/plan` | Personalized 14-day schedule and completion state |
| GET | `/api/activities/reading` | Original reading items |
| GET | `/api/activities/listening` | Listening comprehension prompts (browser speech synthesis can read text aloud) |
| POST | `/api/activities/answer` | Check an answer and persist the result |
| POST | `/api/writing/assess` | Save work and return feedback |
| POST | `/api/speaking/analyze` | Save a recording and locally evaluate an optional browser transcript and timing |
| GET | `/api/history` | Saved writing, answers, recordings, and tutor messages |
| GET | `/api/assessments` | Saved practice history and transcript-based speaking signals; no validated DET estimate is produced |
| POST | `/api/tutor/chat` | Persistent personalized offline tutor or optional configured language-model tutoring |

Offline writing checks only flag a small set of supported patterns and produce **no numerical score**. Configure Ollama or an OpenAI-compatible provider for generative writing/tutoring feedback. Model-generated 0–100 writing rubrics are approximate judgments, not calibrated proficiency measures or DET scores. Provider output is validated for required fields and issue excerpts before it is saved. Provider failures are reported rather than silently replaced with mock feedback.

Speaking uploads store files under `backend/data/recordings` (20 MB maximum per upload). By default the local API returns transcript timing signals only and **no speaking score**. If `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION` are configured and the user explicitly opts in, up to 30 seconds of WAV audio is sent to Azure Speech Pronunciation Assessment. Read-aloud tasks include reference text and request word/phoneme granularity and prosody; open responses are assessed without reference-based phoneme comparison. Azure outputs are model-dependent practice feedback, not validated accent judgments, certified assessment, or DET scores. Browser recognition is a separate opt-in service and may send audio to the browser provider. Recordings and transcripts are private data: protect the machine and database. Development CORS defaults to the Vite localhost origins and does not allow `null`. Packaged Electron explicitly permits the `null` origin needed by its `file:` renderer, but requires a random per-launch bearer token on every API request. Do not expose the development API to an untrusted network.

Reviewer-only question detail, lifecycle decisions, review history, and audio metadata writes require `CLEARPATH_REVIEWER_TOKEN`; set it and `CLEARPATH_REVIEWER_NAME` in `backend/.env`, then restart the API. Review is disabled when the token is unset, and the API records the configured name rather than a client-supplied identity. The reviewer token is one local shared credential, not multi-user RBAC. Practice-data deletion also requires the exact confirmation body described in `API_DOCUMENTATION.md`; it is not an authentication credential.

Configure local generative AI with Ollama by setting `LANGUAGE_MODEL_PROVIDER=ollama`, `OLLAMA_BASE_URL=http://127.0.0.1:11434/v1`, and `OLLAMA_MODEL=qwen3:8b` after pulling that model. For hosted OpenAI-compatible providers, set `LANGUAGE_MODEL_PROVIDER=openai_compatible`, `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL`. `LANGUAGE_MODEL_PROVIDER=auto` uses the compatible provider when a key is set, otherwise it stays offline. Do not place API keys in the frontend.

To enable pronunciation assessment, install `backend/requirements.txt`, create an Azure Speech resource, and set `AZURE_SPEECH_KEY` plus `AZURE_SPEECH_REGION`. Include the installed SDK when rebuilding the PyInstaller backend. Azure charges and service terms apply.

No DET score estimate is available. The exercises are not equated or calibrated to official DET results; an AI opinion or pronunciation provider's 0–100 score cannot be converted to DET points.

For endpoint inventory and security headers, see the root `API_DOCUMENTATION.md` and `PRIVACY_AND_SECURITY.md`.

## Test

```powershell
py -m unittest discover -s backend\tests -v
```
