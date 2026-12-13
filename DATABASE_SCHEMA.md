# Database Schema

SQLite is the persistence layer. `initialize_database()` in `backend/main.py` and `seed_question_bank()` in `backend/services/question_service.py` create tables and selected indexes on startup. There is no general migration/version registry.

## Tables

- Learner records: `profile`, `writing_submissions`, `activity_answers`, `assessments`, `recordings`, `tutor_messages`
- Question/content records: `practice_questions`, `question_versions`, `question_review_history`, `question_quality_reports`, `audio_assets`
- Learning workflows: `learner_task_stats`, `learner_mistakes`, `study_plans`, `diagnostic_sessions`
- Tests: `mock_sessions`, `mock_responses`, `test_blueprints`

Indexes currently cover question lifecycle, question skill/task, due mistakes, and mock-session status/expiry. Foreign keys are enabled per connection.

## Migration and seed behavior

- A backup is created before the existing non-null writing-score table is replaced with its nullable form.
- Recording schema changes add missing transcript/feedback columns in place.
- The question-bank seed process inserts 1,000 records and preserves existing lifecycle state and selected review metadata. Seeded content changes add a version snapshot.
- Version snapshots currently cover question seed changes and review decisions; a complete editorial content-edit/restore workflow is absent.
- A review decision is persisted with the configured server reviewer name; credentials are not stored in SQLite.
- The packaged desktop API capability token is ephemeral and is not stored in the database.

Backups and recordings remain local. Practice-data deletion intentionally preserves the learner profile, question bank, lifecycle/history, and backups; a complete backup retention and restore policy is not implemented.
