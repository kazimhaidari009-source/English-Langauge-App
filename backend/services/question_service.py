from __future__ import annotations

import json
import sqlite3
import shutil
import uuid
import difflib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from backend.content.question_bank import ALLOCATIONS, generate_question_bank


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def validate_question(item: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    required = ("id", "skill", "task_type", "difficulty", "prompt", "content", "explanation", "rubric", "model_answers", "media", "metadata")
    for field in required:
        if field not in item:
            errors.append(f"missing:{field}")
    if not isinstance(item.get("prompt"), str) or len(item["prompt"].strip()) < 20:
        errors.append("prompt:too_short")
    metadata = item.get("metadata") or {}
    if metadata.get("review_status") not in {"approved", "awaiting_human_review", "automatically_validated"}:
        errors.append("review_status:unknown")
    if item.get("skill") not in {"Reading", "Listening", "Writing", "Speaking"}:
        errors.append("skill:invalid")
    if item.get("difficulty") not in {"Beginner", "Lower-intermediate", "Intermediate", "Upper-intermediate", "Advanced"}:
        errors.append("difficulty:invalid")
    if item["skill"] in {"Reading", "Listening"} and item.get("task_type") not in {"Interactive Listening"}:
        if item.get("answer_key") in (None, "", []):
            errors.append("answer_key:missing")
    if item["skill"] in {"Writing", "Speaking"}:
        if not item.get("rubric") or not item.get("model_answers"):
            errors.append("open_response:model_or_rubric_missing")
    media = item.get("media") or {}
    if item["skill"] == "Listening" and media.get("type") not in {"browser_tts", "audio_file"}:
        errors.append("listening_media:missing")
    if item["skill"] == "Listening" and not media.get("reference"):
        errors.append("listening_media:reference_missing")
    return errors


def backup_database(database_path: Path) -> Path | None:
    if not database_path.exists():
        return None
    backup_dir = database_path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    backup_path = backup_dir / f"{database_path.stem}-{stamp}.sqlite3"
    shutil.copy2(database_path, backup_path)
    return backup_path


def seed_question_bank(db: sqlite3.Connection, database_path: Path) -> dict[str, Any]:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS practice_questions (
            id TEXT PRIMARY KEY,
            skill TEXT NOT NULL,
            task_type TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            prompt TEXT NOT NULL,
            content_json TEXT NOT NULL,
            answer_options_json TEXT,
            answer_key_json TEXT,
            accepted_answers_json TEXT,
            explanation TEXT NOT NULL,
            distractor_explanations_json TEXT,
            rubric_json TEXT NOT NULL,
            model_answers_json TEXT NOT NULL,
            media_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            lifecycle_status TEXT NOT NULL DEFAULT 'approved',
            version INTEGER NOT NULL DEFAULT 1,
            source TEXT NOT NULL DEFAULT 'Clearpath original practice',
            created_at TEXT NOT NULL,
            verified_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS mock_sessions (
            id TEXT PRIMARY KEY,
            mode TEXT NOT NULL,
            status TEXT NOT NULL,
            skill TEXT,
            difficulty TEXT,
            question_ids_json TEXT NOT NULL,
            answers_json TEXT NOT NULL DEFAULT '[]',
            started_at TEXT NOT NULL,
            completed_at TEXT,
            expires_at TEXT
        );
        CREATE TABLE IF NOT EXISTS mock_responses (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            question_id TEXT NOT NULL,
            answer_json TEXT NOT NULL,
            score REAL,
            correct INTEGER,
            feedback_json TEXT,
            submitted_at TEXT NOT NULL,
            FOREIGN KEY(session_id) REFERENCES mock_sessions(id) ON DELETE CASCADE,
            FOREIGN KEY(question_id) REFERENCES practice_questions(id)
        );
        CREATE TABLE IF NOT EXISTS learner_task_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            skill TEXT NOT NULL,
            task_type TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            correct INTEGER NOT NULL DEFAULT 0,
            average_score REAL NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL,
            UNIQUE(skill, task_type, difficulty)
        );
        CREATE TABLE IF NOT EXISTS question_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id TEXT NOT NULL,
            version INTEGER NOT NULL,
            snapshot_json TEXT NOT NULL,
            change_reason TEXT,
            recorded_at TEXT NOT NULL,
            FOREIGN KEY(question_id) REFERENCES practice_questions(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS question_review_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id TEXT NOT NULL,
            previous_status TEXT,
            lifecycle_status TEXT NOT NULL,
            reviewer_name TEXT NOT NULL,
            reviewer_note TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            FOREIGN KEY(question_id) REFERENCES practice_questions(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS audio_assets (
            id TEXT PRIMARY KEY,
            reference TEXT NOT NULL,
            file_path TEXT,
            format TEXT,
            duration_seconds REAL,
            voice_metadata_json TEXT,
            provenance TEXT,
            license_note TEXT,
            status TEXT NOT NULL DEFAULT 'fallback',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS question_quality_reports (
            id TEXT PRIMARY KEY,
            question_id TEXT NOT NULL,
            report_json TEXT NOT NULL,
            validator_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(question_id) REFERENCES practice_questions(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS learner_mistakes (
            id TEXT PRIMARY KEY,
            question_id TEXT,
            skill TEXT NOT NULL,
            task_type TEXT NOT NULL,
            learner_answer TEXT,
            correct_answer TEXT,
            error_category TEXT,
            explanation TEXT,
            personal_note TEXT,
            resolved INTEGER NOT NULL DEFAULT 0,
            next_review_at TEXT,
            ease REAL NOT NULL DEFAULT 2.5,
            interval_days REAL NOT NULL DEFAULT 1,
            repetitions INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS revision_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            mistake_id TEXT NOT NULL,
            learner_answer_json TEXT NOT NULL,
            correct INTEGER NOT NULL,
            feedback_json TEXT NOT NULL,
            reviewed_at TEXT NOT NULL,
            FOREIGN KEY(mistake_id) REFERENCES learner_mistakes(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS study_plans (
            id TEXT PRIMARY KEY,
            daily_minutes INTEGER NOT NULL,
            target_exam_date TEXT,
            intensity TEXT NOT NULL,
            focus_json TEXT NOT NULL,
            plan_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS diagnostic_sessions (
            id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            answers_json TEXT NOT NULL,
            baseline_json TEXT,
            confidence REAL,
            started_at TEXT NOT NULL,
            completed_at TEXT
        );
        CREATE TABLE IF NOT EXISTS test_blueprints (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            blueprint_json TEXT NOT NULL,
            version INTEGER NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_questions_lifecycle ON practice_questions(lifecycle_status);
        CREATE INDEX IF NOT EXISTS idx_questions_skill_task ON practice_questions(skill, task_type);
        CREATE INDEX IF NOT EXISTS idx_mistakes_review ON learner_mistakes(next_review_at, resolved);
        CREATE INDEX IF NOT EXISTS idx_revision_attempts_mistake ON revision_attempts(mistake_id, reviewed_at);
        CREATE INDEX IF NOT EXISTS idx_mock_session_status ON mock_sessions(status, expires_at);
        """
    )

    items = generate_question_bank()
    if len(items) != 1000:
        raise RuntimeError(f"Question bank generation returned {len(items)} items, expected exactly 1000.")
    ids = [item["id"] for item in items]
    if len(ids) != len(set(ids)):
        raise RuntimeError("Question bank contains duplicate IDs.")

    invalid = []
    for item in items:
        issues = validate_question(item)
        if issues:
            invalid.append((item["id"], issues))
    if invalid:
        raise RuntimeError(f"Question bank validation failed: {invalid[:10]}")

    for item in items:
        metadata = item["metadata"]
        existing = db.execute(
            """SELECT version, lifecycle_status, prompt, content_json, answer_key_json,
                      accepted_answers_json, metadata_json FROM practice_questions WHERE id=?""",
            (item["id"],),
        ).fetchone()
        if existing:
            existing_metadata = json.loads(existing["metadata_json"]) if existing["metadata_json"] else {}
            metadata = {**metadata, **existing_metadata}
            existing_snapshot = {
                "prompt": existing["prompt"],
                "content": json.loads(existing["content_json"]),
                "answer_key": json.loads(existing["answer_key_json"]) if existing["answer_key_json"] else None,
                "accepted_answers": json.loads(existing["accepted_answers_json"]) if existing["accepted_answers_json"] else [],
                "metadata": existing_metadata,
            }
            current_snapshot = {
                "prompt": item["prompt"],
                "content": item["content"],
                "answer_key": item.get("answer_key"),
                "accepted_answers": item.get("accepted_answers") or [],
                "metadata": item["metadata"],
            }
            if existing_snapshot != current_snapshot:
                db.execute(
                    """INSERT INTO question_versions
                       (question_id, version, snapshot_json, change_reason, recorded_at)
                       VALUES (?, ?, ?, ?, ?)""",
                    (
                        item["id"],
                        existing["version"],
                        json.dumps(existing_snapshot, ensure_ascii=False),
                        "Seeded content revision detected",
                        now(),
                    ),
                )
                metadata = {**metadata, "version": existing["version"] + 1}
        db.execute(
            """INSERT INTO practice_questions (
                id, skill, task_type, difficulty, prompt, content_json, answer_options_json,
                answer_key_json, accepted_answers_json, explanation, distractor_explanations_json,
                rubric_json, model_answers_json, media_json, metadata_json,
                lifecycle_status, version, source, created_at, verified_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'automatically_validated', ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                prompt=excluded.prompt,
                content_json=excluded.content_json,
                explanation=excluded.explanation,
                distractor_explanations_json=excluded.distractor_explanations_json,
                rubric_json=excluded.rubric_json,
                model_answers_json=excluded.model_answers_json,
                media_json=excluded.media_json,
                metadata_json=excluded.metadata_json,
                version=excluded.version,
                verified_at=excluded.verified_at
            """,
            (
                item["id"], item["skill"], item["task_type"], item["difficulty"], item["prompt"],
                json.dumps(item["content"], ensure_ascii=False),
                json.dumps(item.get("answer_options"), ensure_ascii=False),
                json.dumps(item.get("answer_key"), ensure_ascii=False),
                json.dumps(item.get("accepted_answers"), ensure_ascii=False),
                item["explanation"],
                json.dumps(item.get("distractor_explanations") or [], ensure_ascii=False),
                json.dumps(item["rubric"], ensure_ascii=False),
                json.dumps(item["model_answers"], ensure_ascii=False),
                json.dumps(item["media"], ensure_ascii=False),
                json.dumps(metadata, ensure_ascii=False),
                metadata["version"], metadata["source"], now(), metadata["verified_date"],
            ),
        )
    db.commit()
    blueprints = [
        ("clearpath-full-practice", "Full practice simulation", "full", {"duration_minutes": 60, "item_count": 40, "skills": ["Reading", "Listening", "Writing", "Speaking"]}),
        ("clearpath-short-reading", "Short reading assessment", "short", {"duration_minutes": 20, "item_count": 15, "skills": ["Reading"]}),
        ("clearpath-diagnostic", "Indicative diagnostic", "diagnostic", {"duration_minutes": 20, "item_count": 12, "skills": ["Reading", "Listening"]}),
    ]
    for blueprint_id, name, kind, blueprint in blueprints:
        db.execute(
            """INSERT INTO test_blueprints
               (id, name, kind, blueprint_json, version, status, created_at)
               VALUES (?, ?, ?, ?, 1, 'published', ?)
               ON CONFLICT(id) DO NOTHING""",
            (blueprint_id, name, kind, json.dumps(blueprint), now()),
        )
    db.commit()
    return question_summary(db)


def question_summary(db: sqlite3.Connection) -> dict[str, Any]:
    by_lifecycle = {row["lifecycle_status"]: row["count"] for row in db.execute(
        "SELECT lifecycle_status, COUNT(*) AS count FROM practice_questions GROUP BY lifecycle_status"
    )}
    by_category = [
        {"skill": row["skill"], "task_type": row["task_type"], "count": row["count"]}
        for row in db.execute(
            "SELECT skill, task_type, COUNT(*) AS count FROM practice_questions GROUP BY skill, task_type ORDER BY skill, task_type"
        )
    ]
    return {
        "approved": by_lifecycle.get("approved", 0),
        "automatically_validated": by_lifecycle.get("automatically_validated", 0),
        "draft": by_lifecycle.get("draft", 0),
        "awaiting_human_review": by_lifecycle.get("awaiting_human_review", 0),
        "rejected": by_lifecycle.get("rejected", 0),
        "retired": by_lifecycle.get("retired", 0),
        "total": sum(by_lifecycle.values()),
        "by_category": by_category,
    }


def quality_report(db: sqlite3.Connection) -> dict[str, Any]:
    rows = db.execute(
        "SELECT id, skill, task_type, difficulty, prompt, lifecycle_status, answer_key_json, media_json FROM practice_questions"
    ).fetchall()
    passing: list[str] = []
    failing: list[dict[str, Any]] = []
    requiring_review: list[str] = []
    seen_prompts: dict[str, str] = {}
    for row in rows:
        issues: list[str] = []
        prompt = re_normalize(row["prompt"])
        if prompt in seen_prompts:
            issues.append(f"near_duplicate:{seen_prompts[prompt]}")
        else:
            seen_prompts[prompt] = row["id"]
        if row["skill"] in {"Reading", "Listening"} and not row["answer_key_json"]:
            issues.append("missing_answer_key")
        media = json.loads(row["media_json"]) if row["media_json"] else {}
        if row["skill"] == "Listening" and not media.get("reference"):
            issues.append("missing_media_reference")
        if row["lifecycle_status"] in {"draft", "automatically_validated", "awaiting_human_review", "revision_required"}:
            requiring_review.append(row["id"])
        if issues:
            failing.append({"id": row["id"], "issues": issues})
        else:
            passing.append(row["id"])
    by_status = {
        status: count
        for status, count in db.execute(
            "SELECT lifecycle_status, COUNT(*) FROM practice_questions GROUP BY lifecycle_status"
        )
    }
    return {
        "total": len(rows),
        "passing": len(passing),
        "failing": len(failing),
        "requiring_review": len(requiring_review),
        "by_status": by_status,
        "failures": failing[:250],
        "validator_version": "clearpath-content-validator-1",
        "human_validation_required": True,
    }


def re_normalize(value: str) -> str:
    import re
    return " ".join(re.sub(r"[^\w\s]", "", value.casefold()).split())
