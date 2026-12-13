import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

from fastapi.testclient import TestClient

from backend import main


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        data_dir = Path(self.temp.name)
        main.DB_PATH = data_dir / "test.sqlite3"
        main.DATA_DIR = data_dir
        main.RECORDINGS_DIR = data_dir / "recordings"
        self.client = TestClient(main.app)
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.temp.cleanup()

    def test_dashboard_starts_without_fake_det_estimate(self) -> None:
        response = self.client.get("/api/dashboard")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIsNone(data["estimate"]["score"])
        self.assertEqual(data["estimate"]["confidence"], 0)
        self.assertEqual(data["profile"]["target_score"], 150)
        self.assertEqual(data["trend"], [])
        self.assertEqual(self.client.get("/api/health").json()["service"], "clearpath-english")

    def test_existing_database_migration_removes_fake_offline_writing_scores(self) -> None:
        old_path = main.DB_PATH
        migration_path = Path(self.temp.name) / "old.sqlite3"
        main.DB_PATH = migration_path
        try:
            db = sqlite3.connect(migration_path)
            try:
                db.execute(
                    """CREATE TABLE writing_submissions (
                       id TEXT PRIMARY KEY, original_text TEXT NOT NULL, corrected_text TEXT NOT NULL,
                       advanced_text TEXT NOT NULL, practice_score INTEGER NOT NULL, feedback_json TEXT NOT NULL,
                       provider TEXT NOT NULL, created_at TEXT NOT NULL)"""
                )
                db.execute(
                    """INSERT INTO writing_submissions VALUES
                       ('offline-id', 'original text', 'corrected text', '', 61, '{}', 'deterministic_rules', '2026-01-01')"""
                )
                db.commit()
            finally:
                db.close()
            main.initialize_database()
            db = sqlite3.connect(migration_path)
            try:
                row = db.execute("SELECT practice_score FROM writing_submissions WHERE id = 'offline-id'").fetchone()
                score_column = next(info for info in db.execute("PRAGMA table_info(writing_submissions)") if info[1] == "practice_score")
            finally:
                db.close()
            self.assertIsNone(row[0])
            self.assertEqual(score_column[3], 0)
        finally:
            main.DB_PATH = old_path

    def test_activity_answer_is_persisted_and_explained(self) -> None:
        activities = self.client.get("/api/activities/reading").json()["activities"]
        self.assertNotIn("answer", activities[0])
        answer = self.client.post(
            "/api/activities/answer",
            json={"activity_id": activities[0]["id"], "answer": "It accepts the proposal reluctantly as a practical compromise."},
        )
        self.assertEqual(answer.status_code, 200)
        self.assertTrue(answer.json()["correct"])
        self.assertIn("qualified", answer.json()["explanation"])
        self.assertEqual(len(self.client.get("/api/history").json()["activity_answers"]), 1)

    def test_writing_feedback_discloses_method_and_persists_submission(self) -> None:
        response = self.client.post(
            "/api/writing/assess",
            json={"text": "Technology make our lives more complicate. He go to the library, and I definately discuss about this topic every week."},
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["provider"], "deterministic_rules")
        self.assertIsNone(data["practice_score"])
        self.assertIsNone(data["metrics"][0]["score"])
        self.assertIn("Technology makes", data["corrected_version"])
        self.assertIn("more complicated", data["corrected_version"])
        self.assertIn("He goes", data["corrected_version"])
        self.assertIn("definitely", data["corrected_version"])
        self.assertIn("discuss", data["corrected_version"])
        self.assertTrue(data["issues"])
        self.assertEqual(len(self.client.get("/api/history").json()["writing"]), 1)
        self.assertIsNone(self.client.get("/api/history").json()["writing"][0]["practice_score"])

    def test_writing_input_is_validated(self) -> None:
        self.assertEqual(self.client.post("/api/writing/assess", json={"text": "short"}).status_code, 422)

    def test_tutor_provides_persistent_offline_guidance_without_provider(self) -> None:
        with patch.dict(os.environ, {"LANGUAGE_MODEL_PROVIDER": "offline"}, clear=False):
            with patch.dict(os.environ):
                os.environ.pop("OPENAI_API_KEY", None)
                response = self.client.post("/api/tutor/chat", json={"message": "Explain inversion."})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["provider"], "offline_tutor")
        self.assertIn("Rarely", response.json()["reply"])
        self.assertIn("not an AI-generated assessment", response.json()["reply"])
        history = self.client.get("/api/tutor/history").json()
        self.assertTrue(history["offline_tutor_available"])
        self.assertEqual(len(history["messages"]), 2)

    def test_openai_compatible_model_feedback_is_schema_validated(self) -> None:
        feedback = {
            "corrected_version": "The original corrected.",
            "advanced_version": "A polished alternative.",
            "model_answer": "A clear response should develop one relevant position with evidence.",
            "metrics": [{"dimension": "Grammar", "score": 82, "note": "Mostly accurate."}],
            "issues": [{"category": "Word choice", "excerpt": "original", "explanation": "Use a more precise term.", "suggestion": "Consider “initial.”"}],
            "strengths": ["Clear central idea."],
            "recommendations": ["Add a concrete example."],
            "practice_score": 80,
        }
        with patch.dict(os.environ, {"LANGUAGE_MODEL_PROVIDER": "openai_compatible", "OPENAI_API_KEY": "test-key"}, clear=False):
            with patch("backend.main.call_language_model", new_callable=AsyncMock, return_value=json.dumps(feedback)):
                response = self.client.post("/api/writing/assess", json={"text": "The original text is clear and has enough words for a useful assessment."})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["provider"], "configured_language_model")
        self.assertIn("not calibrated", response.json()["label"])

    def test_openai_compatible_provider_sends_configured_bearer_key(self) -> None:
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"choices": [{"message": {"content": "Tutor response"}}]}
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.post.return_value = response
        with patch.dict(
            os.environ,
            {"LANGUAGE_MODEL_PROVIDER": "openai_compatible", "OPENAI_API_KEY": "test-provider-key"},
            clear=False,
        ):
            with patch("backend.main.httpx.AsyncClient", return_value=client):
                result = asyncio.run(main.call_language_model([{"role": "user", "content": "Hello"}]))
        self.assertEqual(result, "Tutor response")
        self.assertEqual(client.post.call_args.kwargs["headers"]["Authorization"], "Bearer test-provider-key")

    def test_selected_openai_provider_does_not_silently_fall_back_without_key(self) -> None:
        with patch.dict(os.environ, {"LANGUAGE_MODEL_PROVIDER": "openai_compatible", "OPENAI_API_KEY": ""}, clear=False):
            response = self.client.post("/api/tutor/chat", json={"message": "Explain inversion."})
        self.assertEqual(response.status_code, 503)
        self.assertIn("not configured", response.json()["detail"])

    def test_model_feedback_rejects_issue_excerpt_not_in_submission(self) -> None:
        feedback = {
            "corrected_version": "The original corrected.",
            "advanced_version": "A polished alternative.",
            "model_answer": "A clear response should develop one relevant position with evidence.",
            "metrics": [],
            "issues": [{"category": "Grammar", "excerpt": "invented phrase", "explanation": "Wrong.", "suggestion": "Fix it."}],
            "strengths": [],
            "recommendations": [],
            "practice_score": 80,
        }
        with patch.dict(os.environ, {"LANGUAGE_MODEL_PROVIDER": "openai_compatible", "OPENAI_API_KEY": "test-key"}, clear=False):
            with patch("backend.main.call_language_model", new_callable=AsyncMock, return_value=json.dumps(feedback)):
                response = self.client.post("/api/writing/assess", json={"text": "The original text is clear and has enough words for a useful assessment."})
        self.assertEqual(response.status_code, 502)
        self.assertIn("does not appear", response.json()["detail"])

    def test_speaking_transcript_is_analyzed_and_persisted(self) -> None:
        response = self.client.post(
            "/api/speaking/analyze",
            files={"audio": ("practice.webm", b"sample audio bytes", "audio/webm")},
            data={
                "transcript": "I decided to speak clearly today and organize my ideas before giving an example and explaining its value to the listener.",
                "duration_seconds": "12",
                "segments_json": '{"segments":[{"text":"I decided to speak clearly today","elapsed_ms":2000},{"text":"and organize my ideas before giving an example","elapsed_ms":6000},{"text":"and explaining its value to the listener","elapsed_ms":9000}]}',
                "expected_text": "I decided to speak clearly today and organize my ideas before giving an example and explaining its value to the listener.",
            },
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("speak clearly", data["transcript"])
        self.assertIsNone(data["practice_score"])
        self.assertEqual(data["speech_rate_wpm"], 105)
        self.assertEqual(data["pause_count"], 2)
        self.assertEqual(data["word_match_percent"], 100)
        self.assertIn("no pronunciation score", data["label"])
        self.assertEqual(len(data["grammar_issues"]), 0)
        saved = self.client.get("/api/history").json()["recordings"]
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0]["transcript"], data["transcript"])
        assessments = self.client.get("/api/assessments").json()["assessments"]
        speaking = next(item for item in assessments if item["skill"] == "Speaking")
        self.assertIsNone(speaking["score"])
        self.assertIn("No pronunciation score", speaking["note"])

    def test_speaking_without_a_transcript_is_not_given_a_fake_score(self) -> None:
        response = self.client.post(
            "/api/speaking/analyze",
            files={"audio": ("practice.webm", b"sample audio bytes", "audio/webm")},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["transcript"])
        self.assertIsNone(response.json()["practice_score"])

    def test_cloud_pronunciation_is_explicit_opt_in_and_returns_provider_scores(self) -> None:
        provider_result = {
            "provider": "azure_speech_pronunciation_assessment",
            "transcript": "The proposal remains uncertain.",
            "pronunciation_score": 84.5,
            "accuracy_score": 88.0,
            "fluency_score": 82.0,
            "completeness_score": 100.0,
            "prosody_score": 79.0,
            "words": [],
            "label": "Azure Speech model assessment · practice only",
        }
        with patch.dict(os.environ, {"AZURE_SPEECH_KEY": "test-key", "AZURE_SPEECH_REGION": "eastus"}, clear=False):
            with patch("backend.main.assess_pronunciation_with_azure", return_value=provider_result) as assess:
                response = self.client.post(
                    "/api/speaking/analyze",
                    files={"audio": ("practice.wav", b"sample audio bytes", "audio/wav")},
                    data={"duration_seconds": "4", "expected_text": "The proposal remains uncertain.", "allow_cloud_assessment": "true"},
                )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["provider"], "azure_speech_pronunciation_assessment")
        self.assertEqual(response.json()["pronunciation_score"], 84.5)
        self.assertEqual(assess.call_args.args[1], "The proposal remains uncertain.")
        stored = self.client.get("/api/assessments").json()["assessments"]
        speech = next(item for item in stored if item["skill"] == "Speaking")
        self.assertEqual(speech["score"], 84.5)
        self.assertIn("not a DET", speech["note"])
        dashboard = self.client.get("/api/dashboard").json()
        speaking_skill = next(item for item in dashboard["skills"] if item["skill"] == "Speaking")
        self.assertEqual(speaking_skill["score"], 84.5)
        self.assertEqual(dashboard["trend"], [])
        self.assertIn("Reading/listening", dashboard["trend_label"])

    def test_cloud_pronunciation_requires_provider_credentials(self) -> None:
        with patch.dict(os.environ, {"AZURE_SPEECH_KEY": "", "AZURE_SPEECH_REGION": ""}, clear=False):
            response = self.client.post(
                "/api/speaking/analyze",
                files={"audio": ("practice.wav", b"sample audio bytes", "audio/wav")},
                data={"duration_seconds": "4", "expected_text": "A reference passage.", "allow_cloud_assessment": "true"},
            )
        self.assertEqual(response.status_code, 503)

    def test_exact_1000_question_bank_is_seeded_as_automatically_validated(self) -> None:
        summary = self.client.get("/api/questions/summary").json()
        self.assertEqual(summary["approved"], 0)
        self.assertEqual(summary["automatically_validated"], 1000)
        self.assertEqual(summary["total"], 1000)
        allocations = {f"{row['skill']}:{row['task_type']}": row["count"] for row in summary["by_category"]}
        self.assertEqual(allocations["Reading:Read and Select"], 100)
        self.assertEqual(allocations["Listening:Listen and Type"], 100)
        self.assertEqual(allocations["Speaking:Speaking Sample"], 45)

    def test_question_retrieval_and_exact_evaluation(self) -> None:
        listed = self.client.get("/api/questions", params={"skill": "Reading", "task_type": "Read and Select", "limit": 5}).json()
        self.assertEqual(listed["total"], 100)
        question = listed["items"][0]
        self.assertNotIn("answer_key", question)
        accepted = question["answer_options"][0]
        correct = self.client.post(f"/api/questions/{question['id']}/evaluate", json={"answer": [accepted]}).json()
        self.assertTrue(correct["correct"])
        self.assertEqual(correct["score"], 100)
        wrong = self.client.post(f"/api/questions/{question['id']}/evaluate", json={"answer": ["communtiy"]}).json()
        self.assertFalse(wrong["correct"])
        self.assertIn("incorrect_selections", wrong)

    def test_listening_evaluation_identifies_missing_words(self) -> None:
        listed = self.client.get("/api/questions", params={"skill": "Listening", "task_type": "Listen and Type", "limit": 1}).json()
        question = listed["items"][0]
        learner_answer = "The advisor explained registration"
        result = self.client.post(f"/api/questions/{question['id']}/evaluate", json={"answer": learner_answer}).json()
        self.assertFalse(result["correct"])
        self.assertLess(result["score"], 100)
        self.assertIn("missing_words", result["alignment"])

    def test_mock_session_practice_and_complete(self) -> None:
        created = self.client.post(
            "/api/mock/sessions",
            json={"mode": "practice", "skill": "Reading", "task_type": "Fill in the Blanks", "item_count": 3},
        )
        self.assertEqual(created.status_code, 200)
        session = created.json()
        self.assertEqual(len(session["question_ids"]), 3)
        submitted = self.client.post(
            f"/api/mock/sessions/{session['id']}/submit",
            json={"question_id": session["question_ids"][0], "answer": "a known answer"},
        )
        self.assertEqual(submitted.status_code, 200)
        self.assertIn("feedback", submitted.json())
        completed = self.client.post(f"/api/mock/sessions/{session['id']}/complete").json()
        self.assertEqual(completed["status"], "completed")
        self.assertEqual(completed["completed_questions"], 1)
        self.assertIn("not an official DET score", completed["note"])

    def test_mock_mode_hides_immediate_answer_feedback(self) -> None:
        created = self.client.post(
            "/api/mock/sessions",
            json={"mode": "mock", "skill": "Listening", "task_type": "Listen and Type", "item_count": 2},
        ).json()
        submitted = self.client.post(
            f"/api/mock/sessions/{created['id']}/submit",
            json={"question_id": created["question_ids"][0], "answer": "a test answer"},
        ).json()
        self.assertTrue(submitted["feedback"]["saved"])
        self.assertIn("does not reveal", submitted["feedback"]["message"])

    def test_adaptive_recommendations_are_transparent(self) -> None:
        result = self.client.get("/api/adaptive/recommendations").json()
        self.assertTrue(result["not_proprietary_adaptive"])
        self.assertIn("Transparent", result["method"])
        self.assertTrue(result["recommendations"])

    def test_question_review_requires_server_credential_and_audits_server_identity(self) -> None:
        question_id = self.client.get("/api/questions", params={"limit": 1}).json()["items"][0]["id"]
        route = f"/api/questions/{question_id}/review"
        with patch.dict(os.environ, {"CLEARPATH_REVIEWER_TOKEN": "review-secret", "CLEARPATH_REVIEWER_NAME": "Test Reviewer"}):
            unauthorized = self.client.post(route, json={"lifecycle_status": "approved"})
            self.assertEqual(unauthorized.status_code, 403)
            private_detail = self.client.get(route)
            self.assertEqual(private_detail.status_code, 403)
            rejected = self.client.post(
                route,
                headers={"X-Reviewer-Token": "review-secret"},
                json={"lifecycle_status": "rejected", "reviewer_name": "Forged Reviewer", "reviewer_note": ""},
            )
            self.assertEqual(rejected.status_code, 422)
            approved = self.client.post(
                route,
                headers={"X-Reviewer-Token": "review-secret"},
                json={"lifecycle_status": "approved", "reviewer_name": "Forged Reviewer", "reviewer_note": "Human review complete."},
            )
            self.assertEqual(approved.status_code, 200)
            self.assertEqual(approved.json()["reviewer"], "Test Reviewer")
            private_detail = self.client.get(route, headers={"X-Reviewer-Token": "review-secret"})
            self.assertIn("answer_key", private_detail.json())
            history = self.client.get(f"/api/questions/{question_id}/review-history", headers={"X-Reviewer-Token": "review-secret"}).json()
            self.assertTrue(history["history"])
            self.assertEqual(history["history"][0]["reviewer_name"], "Test Reviewer")
            self.assertEqual(self.client.get(f"/api/questions/{question_id}/review-history").status_code, 403)

    def test_private_answer_key_is_not_in_public_question_payload(self) -> None:
        question_id = self.client.get("/api/questions", params={"skill": "Reading", "limit": 1}).json()["items"][0]["id"]
        detail = self.client.get(f"/api/questions/{question_id}").json()
        self.assertNotIn("answer_key", detail)
        self.assertNotIn("accepted_answers", detail)

    def test_quality_report_and_test_blueprints(self) -> None:
        report = self.client.get("/api/questions/quality/report").json()
        self.assertEqual(report["total"], 1000)
        self.assertTrue(report["human_validation_required"])
        blueprints = self.client.get("/api/test-blueprints").json()["blueprints"]
        kinds = {item["kind"] for item in blueprints}
        self.assertIn("full", kinds)
        self.assertIn("short", kinds)
        self.assertIn("diagnostic", kinds)

    def test_audio_asset_metadata_is_review_required(self) -> None:
        payload = {
            "id": "audio-001",
            "reference": "Original practice transcript",
            "format": "mp3",
            "duration_seconds": 12.5,
            "voice_metadata": {"accent": "American English", "synthetic": True},
            "provenance": "Original Clearpath asset",
            "license_note": "Awaiting license confirmation",
        }
        self.assertEqual(self.client.post("/api/audio-assets", json=payload).status_code, 503)
        with patch.dict(os.environ, {"CLEARPATH_REVIEWER_TOKEN": "review-secret"}):
            response = self.client.post(
                "/api/audio-assets",
                headers={"X-Reviewer-Token": "review-secret"},
                json=payload,
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "review_required")
        assets = self.client.get("/api/audio-assets").json()["assets"]
        self.assertEqual(assets[0]["id"], "audio-001")

    def test_diagnostic_mistake_and_study_plan_endpoints(self) -> None:
        diagnostic = self.client.get("/api/diagnostic/questions").json()
        self.assertLessEqual(len(diagnostic["items"]), 12)
        answers = {item["id"]: item["answer_options"][0] if item["answer_options"] else "a response" for item in diagnostic["items"]}
        completed = self.client.post("/api/diagnostic/complete", json={"answers": answers})
        self.assertEqual(completed.status_code, 200)
        self.assertIn("limitations", completed.json())
        mistake = self.client.post(
            "/api/mistakes",
            json={"skill": "Reading", "task_type": "Fill in the Blanks", "learner_answer": "affect", "correct_answer": "effect", "error_category": "Vocabulary"},
        )
        self.assertEqual(mistake.status_code, 200)
        mistake_id = mistake.json()["id"]
        reviewed = self.client.post(f"/api/mistakes/{mistake_id}/review", json={"corrected": True, "personal_note": "Practiced the distinction."})
        self.assertEqual(reviewed.status_code, 200)
        plan = self.client.post(
            "/api/study-plan",
            json={"daily_minutes": 60, "intensity": "balanced", "focus": ["Reading", "Vocabulary"]},
        )
        self.assertEqual(plan.status_code, 200)
        self.assertEqual(len(plan.json()["days"]), 7)

    def test_practice_data_delete_removes_learner_records(self) -> None:
        self.client.post("/api/activities/answer", json={"activity_id": "reading-inference-01", "answer": "A test answer"})
        self.client.post("/api/tutor/chat", json={"message": "Explain inversion."})
        missing_confirmation = self.client.delete("/api/privacy/practice-data")
        self.assertEqual(missing_confirmation.status_code, 422)
        response = self.client.request(
            "DELETE",
            "/api/privacy/practice-data",
            json={"confirmation": "DELETE MY PRACTICE DATA"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["deleted"])
        history = self.client.get("/api/history").json()
        self.assertEqual(history["activity_answers"], [])
        self.assertEqual(history["tutor_messages"], [])

    def test_packaged_api_requires_its_electron_capability_token(self) -> None:
        with patch.dict(os.environ, {"CLEARPATH_DESKTOP_TOKEN": "desktop-secret"}):
            self.assertEqual(self.client.get("/api/health").status_code, 401)
            self.assertEqual(
                self.client.get("/api/health", headers={"Authorization": "Bearer wrong"}).status_code,
                401,
            )
            health = self.client.get("/api/health", headers={"Authorization": "Bearer desktop-secret"})
            self.assertEqual(health.status_code, 200)
            self.assertTrue(health.json()["desktop_api_token_required"])
            self.assertEqual(self.client.delete("/api/privacy/practice-data").status_code, 401)

    def test_null_origin_cannot_preflight_destructive_api_by_default(self) -> None:
        response = self.client.options(
            "/api/privacy/practice-data",
            headers={
                "Origin": "null",
                "Access-Control-Request-Method": "DELETE",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
