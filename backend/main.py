from __future__ import annotations

import json
import hmac
import os
import re
import sqlite3
import uuid
from contextlib import asynccontextmanager, contextmanager
from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Any

import anyio
import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from backend.content.question_bank import ALLOCATIONS, generate_question_bank
from backend.services.evaluation import evaluate_objective
from backend.services.question_service import backup_database, seed_question_bank, question_summary, quality_report

load_dotenv(Path(os.getenv("CLEARPATH_CONFIG_DIR", str(Path(__file__).parent))) / ".env")

DATA_DIR = Path(os.getenv("CLEARPATH_DATA_DIR", str(Path(__file__).parent / "data"))).resolve()
DB_PATH = Path(os.getenv("CLEARPATH_DB_PATH", str(DATA_DIR / "clearpath.sqlite3"))).resolve()
RECORDINGS_DIR = DATA_DIR / "recordings"
MAX_AUDIO_BYTES = 20 * 1024 * 1024
ALLOWED_SKILLS = {"writing", "speaking", "reading", "listening"}
NOW = lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")


ACTIVITIES: dict[str, list[dict[str, Any]]] = {
    "reading": [
        {
            "id": "reading-inference-01",
            "kind": "Inference",
            "prompt": "The committee’s report was less an endorsement of the proposal than a cautious acknowledgment that, given the constraints, it might be the least disruptive option available.",
            "question": "What can be inferred about the committee’s attitude?",
            "options": [
                "It supports the proposal without reservation.",
                "It accepts the proposal reluctantly as a practical compromise.",
                "It believes the proposal will remove every constraint.",
                "It has not considered any alternative.",
            ],
            "answer": "It accepts the proposal reluctantly as a practical compromise.",
            "explanation": "“Less an endorsement” and “least disruptive option” signal qualified, pragmatic acceptance rather than enthusiastic support.",
        },
        {
            "id": "reading-vocab-01",
            "kind": "Vocabulary in context",
            "prompt": "Far from being an incidental detail, the footnote proved pivotal: it exposed an assumption on which the entire argument depended.",
            "question": "In this context, what does “pivotal” most nearly mean?",
            "options": ["Decorative", "Controversial", "Crucial", "Unrelated"],
            "answer": "Crucial",
            "explanation": "The footnote exposed an assumption the argument depended on, so it was crucial to the argument.",
        },
        {
            "id": "reading-completion-01",
            "kind": "Sentence completion",
            "prompt": "Although the findings appear conclusive at first glance, the small sample size means they should be interpreted with ____.",
            "question": "Choose the most precise completion.",
            "options": ["caution", "certainty", "indifference", "enthusiasm"],
            "answer": "caution",
            "explanation": "A small sample limits how confidently findings can be generalized; “with caution” expresses that limitation.",
        },
    ],
    "listening": [
        {
            "id": "listening-intent-01",
            "kind": "Speaker intent",
            "prompt": "I see why the team wants to launch on Friday. I’m just wondering whether we’ve left enough time to test the changes properly.",
            "question": "What is the speaker most likely doing?",
            "options": [
                "Rejecting the launch date outright.",
                "Raising a concern about testing time without directly rejecting the plan.",
                "Confirming that testing is complete.",
                "Asking to leave the team.",
            ],
            "answer": "Raising a concern about testing time without directly rejecting the plan.",
            "explanation": "The speaker acknowledges the plan, then uses a tentative question to flag a concern about adequate testing.",
        },
        {
            "id": "listening-detail-01",
            "kind": "Listen and respond",
            "prompt": "The gallery opens at ten, but the guided tour does not begin until half past eleven. Visitors can book a place at the front desk.",
            "question": "When does the guided tour begin?",
            "options": ["10:00", "10:30", "11:00", "11:30"],
            "answer": "11:30",
            "explanation": "“Half past eleven” means 11:30. The gallery opening time is a different detail.",
        },
        {
            "id": "listening-main-idea-01",
            "kind": "Main idea",
            "prompt": "Rather than replacing in-person instruction, the new platform is intended to give students additional practice between classes and help instructors identify which concepts need review.",
            "question": "What is the main purpose of the platform?",
            "options": [
                "To eliminate classroom teaching.",
                "To provide extra practice and help guide review.",
                "To replace instructors with automated tests.",
                "To reduce the number of concepts students study.",
            ],
            "answer": "To provide extra practice and help guide review.",
            "explanation": "The speaker explicitly describes extra between-class practice and helping instructors identify topics for review.",
        },
    ],
}


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS profile (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                proficiency TEXT NOT NULL DEFAULT 'Upper B2–C1',
                target_score INTEGER NOT NULL DEFAULT 150,
                exam_date TEXT NOT NULL,
                plan_start TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS writing_submissions (
                id TEXT PRIMARY KEY,
                original_text TEXT NOT NULL,
                corrected_text TEXT NOT NULL,
                advanced_text TEXT NOT NULL,
                practice_score INTEGER,
                feedback_json TEXT NOT NULL,
                provider TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS activity_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                skill TEXT NOT NULL,
                activity_id TEXT NOT NULL,
                answer TEXT NOT NULL,
                correct INTEGER NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS assessments (
                id TEXT PRIMARY KEY,
                skill TEXT NOT NULL,
                score INTEGER NOT NULL,
                kind TEXT NOT NULL,
                note TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS recordings (
                id TEXT PRIMARY KEY,
                path TEXT NOT NULL,
                bytes INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                transcript TEXT,
                fluency_score INTEGER,
                feedback_json TEXT
            );
            CREATE TABLE IF NOT EXISTS tutor_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        writing_columns = {
            row["name"]: row for row in db.execute("PRAGMA table_info(writing_submissions)")
        }
        if writing_columns.get("practice_score") and writing_columns["practice_score"]["notnull"]:
            backup_database(DB_PATH)
            db.execute(
                """CREATE TABLE writing_submissions_new (
                    id TEXT PRIMARY KEY,
                    original_text TEXT NOT NULL,
                    corrected_text TEXT NOT NULL,
                    advanced_text TEXT NOT NULL,
                    practice_score INTEGER,
                    feedback_json TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )"""
            )
            db.execute(
                """INSERT INTO writing_submissions_new
                   (id, original_text, corrected_text, advanced_text, practice_score, feedback_json, provider, created_at)
                   SELECT id, original_text, corrected_text, advanced_text,
                          CASE WHEN provider = 'configured_language_model' THEN practice_score ELSE NULL END,
                          feedback_json, provider, created_at
                   FROM writing_submissions"""
            )
            db.execute("DROP TABLE writing_submissions")
            db.execute("ALTER TABLE writing_submissions_new RENAME TO writing_submissions")
        recording_columns = {
            row["name"] for row in db.execute("PRAGMA table_info(recordings)")
        }
        for column, definition in (
            ("transcript", "TEXT"),
            ("fluency_score", "INTEGER"),
            ("feedback_json", "TEXT"),
        ):
            if column not in recording_columns:
                db.execute(f"ALTER TABLE recordings ADD COLUMN {column} {definition}")
        db.execute(
            """INSERT OR IGNORE INTO profile
               (id, proficiency, target_score, exam_date, plan_start, created_at)
               VALUES (1, ?, 150, ?, ?, ?)""",
            (
                "Upper B2–C1",
                (date.today() + timedelta(days=14)).isoformat(),
                date.today().isoformat(),
                NOW(),
            ),
        )
        seed_question_bank(db, DB_PATH)


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="Clearpath English API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv(
        "CLEARPATH_CORS_ORIGINS",
        "http://127.0.0.1:5173,http://localhost:5173",
    ).split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Reviewer-Token"],
)


@app.middleware("http")
async def require_desktop_api_token(request, call_next):
    token = os.getenv("CLEARPATH_DESKTOP_TOKEN")
    if token and request.url.path.startswith("/api/") and request.method != "OPTIONS":
        supplied = request.headers.get("Authorization", "")
        if not hmac.compare_digest(supplied.encode("utf-8"), f"Bearer {token}".encode("utf-8")):
            return JSONResponse(
                status_code=401,
                content={"detail": "This desktop API request is not authorized."},
            )
    return await call_next(request)


def require_reviewer(
    reviewer_token: Annotated[str | None, Header(alias="X-Reviewer-Token")] = None,
) -> str:
    expected = os.getenv("CLEARPATH_REVIEWER_TOKEN", "").strip()
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="Question review is disabled. Configure CLEARPATH_REVIEWER_TOKEN and restart the API.",
        )
    if reviewer_token is None or not hmac.compare_digest(
        reviewer_token.encode("utf-8"),
        expected.encode("utf-8"),
    ):
        raise HTTPException(status_code=403, detail="A valid reviewer credential is required.")
    return os.getenv("CLEARPATH_REVIEWER_NAME", "Local reviewer").strip() or "Local reviewer"


class WritingRequest(BaseModel):
    text: str = Field(min_length=20, max_length=12000)


class AnswerRequest(BaseModel):
    activity_id: str = Field(min_length=1, max_length=100)
    answer: str = Field(min_length=1, max_length=500)


class TutorRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


class SpeechSegment(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    elapsed_ms: int = Field(ge=0, le=90_000)


class SpeechSegmentBatch(BaseModel):
    segments: list[SpeechSegment] = Field(max_length=180)


class ProfileUpdate(BaseModel):
    proficiency: str = Field(min_length=2, max_length=50)
    target_score: int = Field(ge=10, le=160)
    exam_date: date


class QuestionAnswerRequest(BaseModel):
    answer: Any
    session_id: str | None = None


class MockSessionRequest(BaseModel):
    mode: str = Field(pattern="^(practice|mock)$")
    skill: str | None = Field(default=None, max_length=20)
    task_type: str | None = Field(default=None, max_length=80)
    difficulty: str | None = Field(default=None, max_length=40)
    item_count: int = Field(default=20, ge=1, le=100)


class MockResponseRequest(BaseModel):
    question_id: str = Field(min_length=1, max_length=100)
    answer: Any


class MistakeRequest(BaseModel):
    question_id: str | None = Field(default=None, max_length=100)
    skill: str = Field(min_length=2, max_length=20)
    task_type: str = Field(min_length=2, max_length=80)
    learner_answer: str = Field(default="", max_length=12000)
    correct_answer: str = Field(default="", max_length=12000)
    error_category: str = Field(default="General", max_length=100)
    explanation: str = Field(default="", max_length=4000)
    personal_note: str = Field(default="", max_length=2000)


class StudyPlanRequest(BaseModel):
    daily_minutes: int = Field(ge=15, le=240)
    target_exam_date: date | None = None
    intensity: str = Field(pattern="^(light|balanced|intensive)$")
    focus: list[str] = Field(default_factory=list, max_length=8)


class DiagnosticRequest(BaseModel):
    answers: dict[str, Any] = Field(min_length=1, max_length=100)


class AudioAssetRequest(BaseModel):
    id: str = Field(min_length=1, max_length=120)
    reference: str = Field(min_length=1, max_length=12000)
    file_path: str | None = Field(default=None, max_length=1000)
    format: str | None = Field(default=None, max_length=20)
    duration_seconds: float | None = Field(default=None, ge=0, le=3600)
    voice_metadata: dict[str, Any] = Field(default_factory=dict)
    provenance: str = Field(default="unlicensed", max_length=2000)
    license_note: str = Field(default="Not verified", max_length=2000)


class QuestionReviewRequest(BaseModel):
    lifecycle_status: str = Field(pattern="^(draft|automatically_validated|awaiting_human_review|revision_required|pilot_testing|approved|rejected|retired)$")
    reviewer_note: str = Field(default="", max_length=2000)


class PracticeDataDeletionRequest(BaseModel):
    confirmation: str = Field(min_length=1, max_length=64)


def utc_date(value: str) -> date:
    return datetime.fromisoformat(value).date()


def calculate_writing_feedback(text: str) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    changes: list[tuple[int, int, str]] = []
    rules: list[tuple[re.Pattern[str], str, str, str]] = [
        (re.compile(r"\balot\b", re.IGNORECASE), "a lot", "Spelling", "“A lot” is written as two words."),
        (re.compile(r"\bdefinately\b", re.IGNORECASE), "definitely", "Spelling", "The standard spelling is “definitely.”"),
        (re.compile(r"\bseperate\b", re.IGNORECASE), "separate", "Spelling", "The standard spelling is “separate.”"),
        (re.compile(r"\bmore better\b", re.IGNORECASE), "better", "Comparison", "“Better” is already comparative; do not add “more.”"),
        (re.compile(r"\bmore easier\b", re.IGNORECASE), "easier", "Comparison", "“Easier” is already comparative; do not add “more.”"),
        (re.compile(r"\bmore complicate\b", re.IGNORECASE), "more complicated", "Word form", "Use the adjective “complicated” after “more.”"),
        (re.compile(r"\bcan able to\b", re.IGNORECASE), "can", "Verb form", "Use the modal “can” directly with the base verb, or say “is able to.”"),
        (re.compile(r"\bshould to\b", re.IGNORECASE), "should", "Verb form", "A modal verb such as “should” takes the base verb without “to.”"),
        (re.compile(r"\bdespite of\b", re.IGNORECASE), "despite", "Preposition", "Use “despite” directly before a noun phrase, or use “in spite of.”"),
        (re.compile(r"\binformations\b", re.IGNORECASE), "information", "Countability", "“Information” is uncountable in standard English; do not add a plural -s."),
        (re.compile(r"\badvices\b", re.IGNORECASE), "advice", "Countability", "“Advice” is uncountable in standard English; say “a piece of advice” when counting."),
        (re.compile(r"\bI am agree\b", re.IGNORECASE), "I agree", "Word form", "“Agree” is a verb; do not use “am” before it."),
        (re.compile(r"\bdiscuss about\b", re.IGNORECASE), "discuss", "Word choice", "“Discuss” takes a direct object; “about” is unnecessary here."),
        (re.compile(r"\bdepend of\b", re.IGNORECASE), "depend on", "Preposition", "The standard expression is “depend on.”"),
        (re.compile(r"\b(technology|education|society|the internet|automation|government|the system)\s+(make|have|do|provide|play|cause|create|require|mean|lead|reduce|increase|improve|help|offer|change|affect)\b", re.IGNORECASE), "", "Subject–verb agreement", "This singular subject takes a third-person singular verb in the present simple."),
        (re.compile(r"\bpeople is\b", re.IGNORECASE), "people are", "Subject–verb agreement", "“People” is plural and takes “are.”"),
        (
            re.compile(r"\b(he|she|it)\s+(go|have|do|say|make|think|want|need|prefer|like|work|believe|feel|provide)\b", re.IGNORECASE),
            "",
            "Subject–verb agreement",
            "In the present simple, a third-person singular subject usually takes an -s verb form.",
        ),
    ]
    for pattern, replacement, category, explanation in rules:
        for match in pattern.finditer(text):
            excerpt = match.group(0)
            if category == "Subject–verb agreement" and pattern.groups == 2:
                verb = match.group(2)
                replacement = match.group(1) + " " + (
                    "has" if verb.lower() == "have" else "does" if verb.lower() == "do"
                    else "plays" if verb.lower() == "play" else "leads" if verb.lower() == "lead"
                    else "causes" if verb.lower() == "cause" else "creates" if verb.lower() == "create"
                    else "provides" if verb.lower() == "provide" else "requires" if verb.lower() == "require"
                    else "means" if verb.lower() == "mean" else "reduces" if verb.lower() == "reduce"
                    else "increases" if verb.lower() == "increase" else "improves" if verb.lower() == "improve"
                    else "helps" if verb.lower() == "help" else "offers" if verb.lower() == "offer"
                    else "changes" if verb.lower() == "change" else "affects" if verb.lower() == "affect"
                    else verb + "es" if verb.lower().endswith(("s", "sh", "ch", "x", "z", "o"))
                    else verb + "s"
                )
            fix = replacement
            if excerpt[:1].isupper():
                fix = fix[:1].upper() + fix[1:]
            issues.append(
                {
                    "category": category,
                    "excerpt": excerpt,
                    "explanation": explanation,
                    "suggestion": f"Use “{fix}.”",
                }
            )
            changes.append((match.start(), match.end(), fix))
    corrected = text
    for start, end, fix in sorted(changes, reverse=True):
        corrected = corrected[:start] + fix + corrected[end:]

    words = re.findall(r"\b[\w'-]+\b", text)
    sentences = [sentence for sentence in re.split(r"(?<=[.!?])\s+", text.strip()) if sentence]
    average_sentence_length = len(words) / max(1, len(sentences))
    metrics = [
        {"dimension": "Grammar & accuracy", "score": None, "note": f"{len(issues)} supported pattern(s) flagged; unrecognized errors are not ruled out."},
        {"dimension": "Vocabulary", "score": None, "note": "No numerical rating: nuance and appropriateness require contextual review."},
        {"dimension": "Organization", "score": None, "note": f"{len(sentences)} sentence(s); organization is not scored by the rule checker."},
        {"dimension": "Idea development", "score": None, "note": f"{len(words)} words; development depends on the prompt and argument."},
    ]
    recommendations = []
    if average_sentence_length < 10:
        recommendations.append("Combine related short statements using a clear subordinate clause, then check that the main idea remains easy to follow.")
    elif average_sentence_length > 28:
        recommendations.append("Split one long sentence and make the relationship between its ideas explicit.")
    if len(issues):
        recommendations.append("Review the flagged pattern, then write a new example of your own before reusing the corrected sentence.")
    if not recommendations:
        recommendations.append("Add one specific example and explain how it supports your main point.")
    return {
        "corrected_version": corrected,
        "advanced_version": "",
        "model_answer": "A strong response should state a clear position, support it with relevant details, address an important limitation or counterpoint, and close with a concise conclusion.",
        "metrics": metrics,
        "issues": issues,
        "strengths": [],
        "recommendations": recommendations,
        "practice_score": None,
        "label": "Rule-based checks only · no score or comprehensive grammar diagnosis",
        "provider": "deterministic_rules",
        "word_count": len(words),
    }


def generate_local_tutor_reply(
    message: str,
    profile: sqlite3.Row,
    pattern_summary: str,
    listening_or_reading_errors: str,
    recent_writing: list[sqlite3.Row],
) -> str:
    question = message.casefold()
    latest_issues: list[dict[str, str]] = []
    if recent_writing:
        latest_issues = json.loads(recent_writing[0]["feedback_json"]).get("issues", [])

    explanations = (
        (("inversion", "negative adverb"), "inversion", "After a negative or limiting adverbial such as “Rarely,” “Only then,” or “Not until,” formal English places the auxiliary before the subject: “Rarely have I seen …” Do not invert after ordinary positive adverbs. Try: “Not until the evidence was reviewed did the team revise its conclusion.”"),
        (("article", "a or an", "the"), "articles", "Use “a/an” for a singular countable noun introduced for the first time (“a proposal”), and “the” when the reader can identify which one (“the proposal we discussed”). Plural and uncountable nouns can take no article when you speak generally: “Research takes time.”"),
        (("present perfect", "past simple"), "verb tense", "Use the past simple for a finished time (“I submitted it yesterday”). Use the present perfect for an experience or result connected to now (“I have submitted it”). Avoid combining a finished time expression with the present perfect."),
        (("condition", "conditional"), "conditionals", "Use the second conditional for an imagined present or future: “If I had more time, I would revise it.” Use the third conditional for an unreal past: “If I had checked the figures, I would have noticed the error.” Keep the if-clause and result clause forms aligned."),
        (("passive",), "the passive voice", "Use the passive when the action or its recipient matters more than the agent: “The results were reviewed by the committee.” Form it with the appropriate form of “be” plus a past participle. Prefer the active voice when it makes responsibility clearer."),
        (("sentence variety", "vary my sentences", "sentence structure"), "sentence variety", "Vary the relationship between ideas, not just sentence length. Combine a reason with its claim (“Because the sample was small, the findings remain tentative”), then use a contrast or concession (“Although …, …”). Keep one controlling idea per sentence."),
        (("discuss about", "depend of", "subject verb", "subject-verb", "grammar", "correct this"), "sentence accuracy", "Check the verb pattern and subject before revising the whole sentence. For example, “discuss a question” takes a direct object, “depend on” takes “on,” and a singular present-simple subject normally takes an -s verb."),
        (("speaking", "fluency", "pronunciation", "speak more"), "speaking practice", "Answer the question directly, add one concrete detail, and explain why it matters. Record a 45–60 second response. On a second attempt, replace fillers with a brief intentional pause and check that each sentence advances your main point."),
        (("det", "exam", "score"), "DET preparation", "I can help you practice, but this app cannot issue or guarantee an official Duolingo English Test score. Work on one timed response, review specific errors, and repeat a parallel task to check whether the skill transfers."),
    )
    topic, explanation = next(
        ((topic, explanation) for triggers, topic, explanation in explanations if any(trigger in question for trigger in triggers)),
        ("the question you raised", "Let’s make this specific. Share the sentence or task you are working on, what you intended to say, and the part that feels uncertain. I’ll help you examine the rule and build a corrected example."),
    )
    personalized = ""
    if latest_issues:
        examples = "; ".join(
            f"{issue['category']}: “{issue['excerpt']}” → {issue['suggestion']}"
            for issue in latest_issues[:2]
        )
        personalized = f"\n\nA pattern from your latest saved writing: {examples}. Apply today’s explanation to a new sentence rather than memorizing the correction."
    elif pattern_summary != "No recurring writing pattern recorded yet.":
        personalized = f"\n\nYour saved writing has also flagged: {pattern_summary}. Keep an eye on these patterns in your next response."
    if listening_or_reading_errors != "No incorrect reading/listening answers recorded yet." and any(term in question for term in ("reading", "listening", "comprehension", "vocabulary")):
        personalized += f"\n\nRecent practice items to review: {listening_or_reading_errors}."
    return (
        f"Let’s work on {topic}. {explanation}{personalized}\n\n"
        f"For your self-reported {profile['proficiency']} level, focus on controlling the structure accurately before making it more complex. "
        f"Quick practice: write one original example and explain why your chosen structure fits. "
        f"I’ll review it with you. This offline feedback is a study aid, not an AI-generated assessment."
    )


def build_speaking_feedback(
    transcript: str,
    duration_seconds: float,
    segments: list[SpeechSegment],
    expected_text: str,
) -> dict[str, Any]:
    words = re.findall(r"\b[\w'-]+\b", transcript)
    normalized_words = [word.casefold() for word in words]
    fillers = [
        match.group(0).casefold()
        for match in re.finditer(r"\b(?:um+|uh+|erm+|like|you know|I mean)\b", transcript, re.IGNORECASE)
    ]
    pace = round(len(words) / duration_seconds * 60) if duration_seconds > 0 else None
    pause_count = sum(
        1 for previous, current in zip(segments, segments[1:])
        if current.elapsed_ms - previous.elapsed_ms > 1500
    )
    notes: list[str] = []
    if not transcript.strip():
        return {
            "transcript": None,
            "practice_score": None,
            "speech_rate_wpm": pace,
            "pause_count": pause_count,
            "fillers": [],
            "grammar_issues": [],
            "word_match_percent": None,
            "expected_text_feedback": None,
            "notes": ["Speech recognition did not return a transcript. The recording was saved; try a supported browser and check microphone and network permissions."],
            "label": "No transcript available",
        }
    if pace is not None:
        if pace < 90:
            notes.append(f"Your measured pace was {pace} words per minute. Try linking neighboring ideas more smoothly without rushing.")
        elif pace > 190:
            notes.append(f"Your measured pace was {pace} words per minute. Slow down slightly at key points so your ideas remain easy to follow.")
        else:
            notes.append(f"Your measured pace was {pace} words per minute, within a broad conversational practice range.")
    if pause_count:
        notes.append(f"The recognition transcript showed {pause_count} pause(s) longer than 1.5 seconds between recognized phrases. Use a short planning pause rather than restarting a sentence.")
    if fillers:
        notes.append(f"The transcript contained {len(fillers)} possible filler word(s): {', '.join(fillers[:8])}. Automatic speech recognition can mistake words, so check the recording before treating these as errors.")
    if len(words) < 20:
        notes.append("Develop your response with one specific example and a sentence explaining what you learned.")
    elif not notes:
        notes.append("Your response was transcribed. Review the transcript and record a second take with a clearer main point and supporting detail.")

    grammar_feedback = calculate_writing_feedback(transcript)
    grammar_issues = grammar_feedback["issues"]
    if grammar_issues:
        notes.append(
            "The basic transcript checker flagged: "
            + "; ".join(
                f"{issue['category']} in “{issue['excerpt']}”"
                for issue in grammar_issues[:3]
            )
            + ". Check the recording, since transcription errors can affect these flags."
        )

    match_percent = None
    match_feedback = None
    if expected_text.strip():
        reference_words = re.findall(r"\b[\w'-]+\b", expected_text.casefold())
        if reference_words:
            previous_row = list(range(len(reference_words) + 1))
            for row_index, recognized_word in enumerate(normalized_words, start=1):
                current_row = [row_index]
                for column_index, reference_word in enumerate(reference_words, start=1):
                    current_row.append(
                        min(
                            current_row[column_index - 1] + 1,
                            previous_row[column_index] + 1,
                            previous_row[column_index - 1] + (recognized_word != reference_word),
                        )
                    )
                previous_row = current_row
            errors = previous_row[-1]
            match_percent = max(0, round(100 * (1 - errors / max(1, len(reference_words)))))
            match_feedback = (
                f"The browser recognizer matched {match_percent}% of the reference words. "
                "This is an approximate intelligibility signal, not a phoneme-level pronunciation grade; background noise, accent, and recognition errors affect it."
            )
            notes.append(match_feedback)

    return {
        "transcript": transcript.strip(),
        "practice_score": None,
        "speech_rate_wpm": pace,
        "pause_count": pause_count,
        "fillers": fillers[:12],
        "grammar_issues": grammar_issues[:8],
        "word_match_percent": match_percent,
        "expected_text_feedback": match_feedback,
        "notes": notes,
        "label": "Transcript timing signals only · no pronunciation score",
    }


def language_model_provider() -> str:
    provider = os.getenv("LANGUAGE_MODEL_PROVIDER", "auto").strip().casefold()
    if provider == "auto":
        if os.getenv("OPENAI_API_KEY"):
            return "openai_compatible"
        return "offline"
    return provider


def model_requested() -> bool:
    return language_model_provider() in {"ollama", "openai_compatible"}


def model_configured() -> bool:
    provider = language_model_provider()
    if provider == "ollama":
        return True
    if provider == "openai_compatible":
        return bool(os.getenv("OPENAI_API_KEY"))
    if provider == "offline":
        return False
    raise HTTPException(
        status_code=503,
        detail="LANGUAGE_MODEL_PROVIDER must be auto, offline, ollama, or openai_compatible.",
    )


def configured_model_name() -> str:
    if language_model_provider() == "ollama":
        return os.getenv("OLLAMA_MODEL", "qwen3:8b")
    return os.getenv("OPENAI_MODEL", "gpt-4o-mini")


async def call_language_model(messages: list[dict[str, str]]) -> str:
    provider = language_model_provider()
    if provider == "ollama":
        api_key = "ollama"
        base_url = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
        model = configured_model_name()
    elif provider == "openai_compatible":
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise HTTPException(status_code=503, detail="The OpenAI-compatible provider is selected, but OPENAI_API_KEY is not configured.")
        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        model = configured_model_name()
    else:
        raise HTTPException(
            status_code=503,
            detail="No generative language model is configured. Select Ollama or an OpenAI-compatible provider in the backend .env file.",
        )
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            response = await client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model, "messages": messages, "temperature": 0.3},
            )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise HTTPException(status_code=502, detail="The configured language model returned an empty response.")
        return content.strip()
    except HTTPException:
        raise
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as error:
        detail = (
            "The local Ollama model could not be reached. Start Ollama and pull the configured model."
            if provider == "ollama"
            else "The configured OpenAI-compatible language-model provider failed. Check its URL, key, model name, and connectivity."
        )
        raise HTTPException(status_code=502, detail=detail) from error


def validate_language_model_feedback(feedback: Any, source_text: str) -> dict[str, Any]:
    if not isinstance(feedback, dict):
        raise HTTPException(status_code=502, detail="The language model returned feedback in an invalid format.")

    def require_text(key: str) -> str:
        value = feedback.get(key)
        if not isinstance(value, str) or not value.strip():
            raise HTTPException(status_code=502, detail=f"The language model omitted required field: {key}.")
        return value.strip()

    corrected = require_text("corrected_version")
    advanced = require_text("advanced_version")
    model_answer = require_text("model_answer")
    for key in ("metrics", "issues", "strengths", "recommendations"):
        if not isinstance(feedback.get(key), list):
            raise HTTPException(status_code=502, detail=f"The language model returned an invalid {key} list.")

    metrics: list[dict[str, Any]] = []
    for metric in feedback["metrics"]:
        if not isinstance(metric, dict) or not isinstance(metric.get("dimension"), str) or not isinstance(metric.get("note"), str):
            raise HTTPException(status_code=502, detail="The language model returned an invalid writing metric.")
        score = metric.get("score")
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100:
            raise HTTPException(status_code=502, detail="The language model returned a writing metric outside 0–100.")
        metrics.append({"dimension": metric["dimension"].strip(), "score": round(score), "note": metric["note"].strip()})

    issues: list[dict[str, str]] = []
    for issue in feedback["issues"]:
        if not isinstance(issue, dict):
            raise HTTPException(status_code=502, detail="The language model returned an invalid writing issue.")
        values = {key: issue.get(key) for key in ("category", "excerpt", "explanation", "suggestion")}
        if not all(isinstance(value, str) and value.strip() for value in values.values()):
            raise HTTPException(status_code=502, detail="The language model returned an incomplete writing issue.")
        if values["excerpt"].casefold() not in source_text.casefold():
            raise HTTPException(status_code=502, detail="The language model referenced text that does not appear in your submission.")
        issues.append({key: value.strip() for key, value in values.items()})

    score = feedback.get("practice_score")
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100:
        raise HTTPException(status_code=502, detail="The language model returned an invalid practice rubric score.")
    if not all(isinstance(item, str) for item in feedback["strengths"] + feedback["recommendations"]):
        raise HTTPException(status_code=502, detail="The language model returned invalid strengths or recommendations.")
    return {
        "corrected_version": corrected,
        "advanced_version": advanced,
        "model_answer": model_answer,
        "metrics": metrics,
        "issues": issues,
        "strengths": [item.strip() for item in feedback["strengths"]],
        "recommendations": [item.strip() for item in feedback["recommendations"]],
        "practice_score": round(score),
    }


def pronunciation_assessment_configured() -> bool:
    return bool(os.getenv("AZURE_SPEECH_KEY") and os.getenv("AZURE_SPEECH_REGION"))


def speech_sdk_available() -> bool:
    try:
        import azure.cognitiveservices.speech  # noqa: F401
    except (ImportError, OSError):
        return False
    return True


def assess_pronunciation_with_azure(audio_path: Path, reference_text: str) -> dict[str, Any]:
    if not pronunciation_assessment_configured():
        raise HTTPException(status_code=503, detail="Azure Speech pronunciation assessment is not configured.")
    try:
        import azure.cognitiveservices.speech as speechsdk
    except ImportError as error:
        raise HTTPException(
            status_code=503,
            detail="Azure Speech SDK is not installed. Run pip install -r backend\\requirements.txt.",
        ) from error

    try:
        speech_config = speechsdk.SpeechConfig(
            subscription=os.environ["AZURE_SPEECH_KEY"],
            region=os.environ["AZURE_SPEECH_REGION"],
        )
        audio_config = speechsdk.audio.AudioConfig(filename=str(audio_path))
        recognizer = speechsdk.SpeechRecognizer(
            speech_config=speech_config,
            language="en-US",
            audio_config=audio_config,
        )
        assessment_config = speechsdk.PronunciationAssessmentConfig(
            reference_text=reference_text,
            grading_system=speechsdk.PronunciationAssessmentGradingSystem.HundredMark,
            granularity=speechsdk.PronunciationAssessmentGranularity.Phoneme,
            enable_miscue=bool(reference_text.strip()),
        )
        assessment_config.enable_prosody_assessment()
        assessment_config.apply_to(recognizer)
        result = recognizer.recognize_once_async().get()
        if result.reason != speechsdk.ResultReason.RecognizedSpeech:
            reason = (
                result.cancellation_details.error_details
                if result.reason == speechsdk.ResultReason.Canceled
                else "No speech was recognized."
            )
            raise HTTPException(status_code=422, detail=f"Azure Speech could not assess this recording: {reason}")

        assessment = speechsdk.PronunciationAssessmentResult(result)
        words: list[dict[str, Any]] = []
        for item in assessment.words or []:
            words.append(
                {
                    "word": item.word,
                    "accuracy_score": item.accuracy_score,
                    "error_type": str(item.error_type) if item.error_type else None,
                    "phonemes": [
                        {"phoneme": phoneme.phoneme, "accuracy_score": phoneme.accuracy_score}
                        for phoneme in (item.phonemes or [])
                    ],
                }
            )
        return {
            "provider": "azure_speech_pronunciation_assessment",
            "transcript": result.text,
            "pronunciation_score": assessment.pronunciation_score,
            "accuracy_score": assessment.accuracy_score,
            "fluency_score": assessment.fluency_score,
            "completeness_score": assessment.completeness_score,
            "prosody_score": getattr(assessment, "prosody_score", None),
            "words": words,
            "label": "Azure Speech model assessment · practice only, not a DET or certified pronunciation result",
        }
    except HTTPException:
        raise
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail="Azure Speech pronunciation assessment failed. Check the resource key, region, supported audio, and network connection.",
        ) from error


@app.get("/api/health")
def health() -> dict[str, Any]:
    provider = language_model_provider()
    model_configured_now = model_configured()
    return {
        "service": "clearpath-english",
        "ok": True,
        "desktop_api_token_required": bool(os.getenv("CLEARPATH_DESKTOP_TOKEN")),
        "database": str(DB_PATH),
        "language_model_configured": model_configured_now,
        "language_model_provider": provider if model_requested() else "offline",
        "language_model": configured_model_name() if model_requested() else None,
        "language_model_status": (
            "configured"
            if model_configured_now
            else "missing_api_key"
            if provider == "openai_compatible"
            else "offline"
        ),
        "offline_tutor_available": True,
        "writing_method": (
            "generative language model"
            if model_configured_now
            else "selected generative provider is missing credentials"
            if model_requested()
            else "limited rule-based corrections; no numerical score"
        ),
        "pronunciation_assessment_configured": pronunciation_assessment_configured(),
        "pronunciation_assessment_sdk_available": speech_sdk_available(),
        "pronunciation_assessment_provider": "Azure Speech" if pronunciation_assessment_configured() else None,
        "det_score_estimate_available": False,
        "det_score_estimate_reason": "No validated mapping from these practice tasks to the official DET scale is available.",
    }


@app.get("/api/profile")
def get_profile() -> dict[str, Any]:
    with connect() as db:
        return dict(db.execute("SELECT * FROM profile WHERE id = 1").fetchone())


@app.put("/api/profile")
def update_profile(update: ProfileUpdate) -> dict[str, Any]:
    with connect() as db:
        db.execute(
            "UPDATE profile SET proficiency = ?, target_score = ?, exam_date = ? WHERE id = 1",
            (update.proficiency, update.target_score, update.exam_date.isoformat()),
        )
    return get_profile()


@app.get("/api/diagnostic/questions")
def get_diagnostic_questions() -> dict[str, Any]:
    with connect() as db:
        rows = db.execute(
            """SELECT id, skill, task_type, difficulty, prompt, content_json,
                      answer_options_json, media_json, lifecycle_status
               FROM practice_questions
               WHERE skill IN ('Reading','Listening')
                 AND lifecycle_status IN ('approved','automatically_validated')
               ORDER BY CASE difficulty
                 WHEN 'Beginner' THEN 1 WHEN 'Lower-intermediate' THEN 2
                 WHEN 'Intermediate' THEN 3 WHEN 'Upper-intermediate' THEN 4 ELSE 5 END,
                 id LIMIT 12"""
        ).fetchall()
    items = []
    for row in rows:
        items.append({
            "id": row["id"],
            "skill": row["skill"],
            "task_type": row["task_type"],
            "difficulty": row["difficulty"],
            "prompt": row["prompt"],
            "content": json.loads(row["content_json"]),
            "answer_options": json.loads(row["answer_options_json"]) if row["answer_options_json"] else None,
            "media": json.loads(row["media_json"]),
            "lifecycle_status": row["lifecycle_status"],
        })
    return {
        "items": items,
        "confidence_note": "An indicative baseline from a short diagnostic, not a calibrated proficiency level.",
        "estimated_scope": "Reading and listening only",
    }


@app.post("/api/diagnostic/complete")
def complete_diagnostic(payload: DiagnosticRequest) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    with connect() as db:
        for question_id, answer in payload.answers.items():
            row = db.execute(
                "SELECT * FROM practice_questions WHERE id=? AND lifecycle_status IN ('approved','automatically_validated')",
                (question_id,),
            ).fetchone()
            if not row:
                continue
            question = deserialize_question(row)
            result = evaluate_objective(question, answer)
            results.append({
                "skill": question["skill"],
                "task_type": question["task_type"],
                "difficulty": question["difficulty"],
                "correct": result["correct"],
                "score": result["score"],
            })
    by_skill: dict[str, list[dict[str, Any]]] = {}
    for result in results:
        by_skill.setdefault(result["skill"], []).append(result)
    baseline = {}
    for skill, skill_results in by_skill.items():
        average = round(sum(item["score"] for item in skill_results) / max(1, len(skill_results)))
        baseline[skill] = {
            "indicative_score": average,
            "confidence": "low" if len(skill_results) < 4 else "moderate",
        }
    confidence = round(min(0.9, len(results) / 12 * 0.8), 2)
    session_id = str(uuid.uuid4())
    with connect() as db:
        db.execute(
            """INSERT INTO diagnostic_sessions
               (id, status, answers_json, baseline_json, confidence, started_at, completed_at)
               VALUES (?, 'completed', ?, ?, ?, ?, ?)""",
            (session_id, json.dumps(payload.answers), json.dumps(baseline), confidence, NOW(), NOW()),
        )
    return {
        "id": session_id,
        "baseline": baseline,
        "confidence": confidence,
        "limitations": "Indicative only; writing and speaking are not assessed and this is not a calibrated CEFR or DET estimate.",
        "next_steps": [
            "Complete a writing submission for evidence about grammar and organization.",
            "Complete an opt-in speaking recording for a separate practice assessment.",
            "Use the weakest measured reading/listening task as the next practice target.",
        ],
    }


@app.post("/api/mistakes")
def create_mistake(payload: MistakeRequest) -> dict[str, Any]:
    mistake_id = str(uuid.uuid4())
    now = NOW()
    next_review = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(timespec="seconds")
    with connect() as db:
        db.execute(
            """INSERT INTO learner_mistakes
               (id, question_id, skill, task_type, learner_answer, correct_answer, error_category,
                explanation, personal_note, resolved, next_review_at, ease, interval_days, repetitions, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, 2.5, 1, 0, ?, ?)""",
            (
                mistake_id, payload.question_id, payload.skill, payload.task_type,
                payload.learner_answer, payload.correct_answer, payload.error_category,
                payload.explanation, payload.personal_note, next_review, now, now,
            ),
        )
    return {"id": mistake_id, "next_review_at": next_review}


@app.get("/api/mistakes")
def list_mistakes() -> dict[str, Any]:
    with connect() as db:
        rows = [dict(row) for row in db.execute(
            "SELECT * FROM learner_mistakes ORDER BY resolved, next_review_at, created_at DESC"
        )]
    return {"mistakes": rows}


class MistakeReviewRequest(BaseModel):
    corrected: bool
    personal_note: str = Field(default="", max_length=2000)


@app.post("/api/mistakes/{mistake_id}/review")
def review_mistake(mistake_id: str, payload: MistakeReviewRequest) -> dict[str, Any]:
    with connect() as db:
        row = db.execute("SELECT * FROM learner_mistakes WHERE id=?", (mistake_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Mistake not found.")
        ease = float(row["ease"])
        interval = float(row["interval_days"])
        repetitions = int(row["repetitions"])
        if payload.corrected:
            repetitions += 1
            ease = max(1.3, ease + 0.08)
            interval = max(1, interval * ease) if repetitions > 1 else 3
        else:
            repetitions = 0
            ease = max(1.3, ease - 0.2)
            interval = 1
        next_review = (datetime.now(timezone.utc) + timedelta(days=round(interval))).isoformat(timespec="seconds")
        db.execute(
            """UPDATE learner_mistakes
               SET resolved=?, personal_note=?, ease=?, interval_days=?, repetitions=?,
                   next_review_at=?, updated_at=?
               WHERE id=?""",
            (
                int(payload.corrected and repetitions >= 3),
                payload.personal_note,
                ease,
                interval,
                repetitions,
                next_review,
                NOW(),
                mistake_id,
            ),
        )
    return {
        "id": mistake_id,
        "resolved": bool(payload.corrected and repetitions >= 3),
        "next_review_at": next_review,
        "method": "Transparent configurable spaced-repetition interval",
    }


@app.get("/api/revisions/due")
def due_revisions() -> dict[str, Any]:
    now = NOW()
    with connect() as db:
        rows = [dict(row) for row in db.execute(
            "SELECT * FROM learner_mistakes WHERE resolved=0 AND next_review_at<=? ORDER BY next_review_at",
            (now,),
        )]
    return {"revisions": rows}


@app.post("/api/study-plan")
def create_study_plan(payload: StudyPlanRequest) -> dict[str, Any]:
    plan_id = str(uuid.uuid4())
    now = NOW()
    focus = payload.focus or ["Reading", "Listening", "Writing", "Speaking"]
    plan = [
        {
            "day": day,
            "minutes": payload.daily_minutes,
            "focus": focus[(day - 1) % len(focus)],
            "activity": "Targeted practice followed by one mistake review",
        }
        for day in range(1, 8)
    ]
    with connect() as db:
        db.execute(
            """INSERT INTO study_plans
               (id, daily_minutes, target_exam_date, intensity, focus_json, plan_json, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                plan_id,
                payload.daily_minutes,
                payload.target_exam_date.isoformat() if payload.target_exam_date else None,
                payload.intensity,
                json.dumps(focus),
                json.dumps(plan),
                now,
                now,
            ),
        )
    return {"id": plan_id, "days": plan, "intensity": payload.intensity}


@app.get("/api/dashboard")
def dashboard() -> dict[str, Any]:
    with connect() as db:
        profile = dict(db.execute("SELECT * FROM profile WHERE id = 1").fetchone())
        latest_scores: dict[str, int | float | None] = {skill: None for skill in ALLOWED_SKILLS}
        latest_writing = db.execute(
            """SELECT practice_score, created_at, feedback_json FROM writing_submissions
               WHERE provider = 'configured_language_model' ORDER BY created_at DESC LIMIT 1"""
        ).fetchone()
        if latest_writing:
            latest_scores["writing"] = latest_writing["practice_score"]
        latest_speaking = db.execute(
            """SELECT json_extract(feedback_json, '$.pronunciation_score') AS score FROM recordings
               WHERE json_extract(feedback_json, '$.provider') = 'azure_speech_pronunciation_assessment'
               ORDER BY created_at DESC LIMIT 1"""
        ).fetchone()
        if latest_speaking and latest_speaking["score"] is not None:
            latest_scores["speaking"] = latest_speaking["score"]
        for row in db.execute(
            """SELECT skill, ROUND(100.0 * AVG(correct)) AS score
               FROM (SELECT skill, correct FROM activity_answers ORDER BY created_at DESC LIMIT 30)
               GROUP BY skill"""
        ):
            latest_scores[row["skill"]] = row["score"]
        changes: dict[str, int | None] = {skill: None for skill in ALLOWED_SKILLS}
        writing_history = db.execute(
            """SELECT practice_score FROM writing_submissions WHERE provider = 'configured_language_model'
               ORDER BY created_at DESC LIMIT 10"""
        ).fetchall()
        if len(writing_history) >= 2:
            recent = [row["practice_score"] for row in writing_history[:5]]
            previous = [row["practice_score"] for row in writing_history[5:10]]
            if previous:
                changes["writing"] = round(sum(recent) / len(recent) - sum(previous) / len(previous))
        for skill in ("reading", "listening"):
            answers = db.execute(
                "SELECT correct FROM activity_answers WHERE skill = ? ORDER BY created_at DESC LIMIT 10",
                (skill,),
            ).fetchall()
            if len(answers) >= 2:
                recent = [row["correct"] for row in answers[:5]]
                previous = [row["correct"] for row in answers[5:10]]
                if previous:
                    changes[skill] = round(
                        100 * (sum(recent) / len(recent) - sum(previous) / len(previous))
                    )
        recent: list[dict[str, Any]] = []
        for row in db.execute(
            """SELECT 'Writing' AS skill, 'Writing review' AS title, created_at, practice_score AS score
               FROM writing_submissions WHERE provider = 'configured_language_model'
               UNION ALL
               SELECT skill, activity_id AS title, created_at, correct * 100 AS score FROM activity_answers
               UNION ALL
               SELECT 'Speaking', 'Azure Speech assessment', created_at,
                      json_extract(feedback_json, '$.pronunciation_score') AS score
               FROM recordings
               WHERE json_extract(feedback_json, '$.provider') = 'azure_speech_pronunciation_assessment'
               ORDER BY created_at DESC LIMIT 6"""
        ):
            recent.append(
                {
                    "skill": row["skill"].capitalize(),
                    "title": row["title"].replace("-", " ").capitalize(),
                    "date": row["created_at"],
                    "score": row["score"],
                    "detail": (
                        "Azure pronunciation model output · not DET"
                        if row["skill"] == "Speaking"
                        else "Approximate AI rubric · not DET"
                        if row["skill"] == "Writing"
                        else f"{row['score']}% correct on one practice item"
                    ),
                }
            )
        score_rows = list(
            db.execute(
                """SELECT date(created_at) AS day, ROUND(AVG(correct) * 100) AS score
                   FROM activity_answers GROUP BY day ORDER BY day DESC LIMIT 14"""
            )
        )
        trend_by_day: dict[str, list[int]] = {}
        for row in score_rows:
            trend_by_day.setdefault(row["day"], []).append(row["score"])
        trend = [{"day": day[5:], "score": round(sum(scores) / len(scores))} for day, scores in sorted(trend_by_day.items())]
        priorities = []
        for skill in ("speaking", "listening", "writing", "reading"):
            if latest_scores[skill] is None:
                reason, impact = "Complete a baseline activity", "Start here"
            elif latest_scores[skill] < 70:
                reason, impact = "Build accuracy and consistency", "High impact"
            elif latest_scores[skill] < 85:
                reason, impact = "Refine speed and precision", "Focused practice"
            else:
                reason, impact = "Maintain this strength", "Keep it up"
            priorities.append({"skill": skill.capitalize(), "reason": reason, "impact": impact})
        days_remaining = max(0, (utc_date(profile["exam_date"]) - date.today()).days)
        question_bank = question_summary(db)
        completed_questions = db.execute(
            "SELECT COUNT(DISTINCT activity_id) AS count FROM activity_answers"
        ).fetchone()["count"]
        total_answers = db.execute("SELECT COUNT(*) AS count FROM activity_answers").fetchone()["count"]
        average_answer = db.execute("SELECT AVG(correct) AS score FROM activity_answers").fetchone()["score"]
        learner_accuracy = round(100 * average_answer) if total_answers > 0 and average_answer is not None else None
    return {
        "profile": {
            "proficiency": profile["proficiency"],
            "target_score": profile["target_score"],
            "exam_date": profile["exam_date"],
            "days_remaining": days_remaining,
            "streak": _streak(),
        },
        "estimate": {"score": None, "range": None, "confidence": 0, "label": "No validated DET baseline"},
        "skills": [
            {"skill": skill.capitalize(), "score": latest_scores[skill], "change": changes[skill]}
            for skill in ("writing", "speaking", "reading", "listening")
        ],
        "recent": recent,
        "priorities": priorities,
        "trend": trend,
        "trend_label": "Reading/listening answers correct (%) · not a DET estimate",
        "question_bank": {
            **question_bank,
            "completed_by_learner": completed_questions,
            "accuracy": learner_accuracy,
        },
    }


def _streak() -> int:
    with connect() as db:
        rows = db.execute(
            """SELECT DISTINCT date(created_at) AS day FROM (
                 SELECT created_at FROM writing_submissions
                 UNION ALL SELECT created_at FROM activity_answers
               ) ORDER BY day DESC"""
        ).fetchall()
    days = {date.fromisoformat(row["day"]) for row in rows}
    count, current = 0, date.today()
    if current not in days:
        current -= timedelta(days=1)
    while current in days:
        count += 1
        current -= timedelta(days=1)
    return count


@app.get("/api/plan")
def get_plan() -> dict[str, Any]:
    with connect() as db:
        profile = db.execute("SELECT plan_start, exam_date FROM profile WHERE id = 1").fetchone()
        start = utc_date(profile["plan_start"])
        end = utc_date(profile["exam_date"])
        rows = db.execute("SELECT DISTINCT date(created_at) AS day FROM writing_submissions UNION SELECT DISTINCT date(created_at) FROM activity_answers").fetchall()
        writing = db.execute(
            """SELECT practice_score FROM writing_submissions
               WHERE provider = 'configured_language_model' ORDER BY created_at DESC LIMIT 5"""
        ).fetchall()
        activity_scores = db.execute(
            "SELECT skill, ROUND(AVG(correct) * 100) AS score FROM activity_answers GROUP BY skill"
        ).fetchall()
    completed = {date.fromisoformat(row["day"]) for row in rows}
    measured_scores = {row["skill"]: row["score"] for row in activity_scores}
    if writing:
        measured_scores["writing"] = round(sum(row["practice_score"] for row in writing) / len(writing))
    weakest = min(measured_scores, key=measured_scores.get) if measured_scores else None
    today_focus = {
        "writing": "Personalized writing review and sentence accuracy",
        "reading": "Targeted reading inference and vocabulary",
        "listening": "Targeted listening details and speaker intent",
    }
    focus = [
        "Start a reading practice baseline",
        "Speaking fluency and pacing",
        "Writing clarity and sentence variety",
        "Reading inference and vocabulary",
        "Listening details and dictation",
        "Advanced grammar and sentence control",
        "Timed mixed-skills practice",
        "Review your recurring error patterns",
        "Speaking and writing under time pressure",
        "Reading speed and precise inference",
        "Listening detail and speaker intent",
        "Full-length mock practice and review",
        "Target your highest-impact weakness",
        "Light review and exam-day routine",
    ]
    days = []
    for index in range(14):
        current_day = start + timedelta(days=index)
        if current_day > end:
            break
        day_focus = focus[index]
        if current_day == date.today() and weakest:
            day_focus = today_focus.get(weakest, day_focus)
        days.append(
            {
                "day": index + 1,
                "date": current_day.isoformat(),
                "focus": day_focus,
                "minutes": 60 if index not in (0, 6, 11) else 90,
                "completed": current_day in completed,
            }
        )
    return {"days": days}


@app.get("/api/activities/{skill}")
def get_activities(skill: str) -> dict[str, Any]:
    normalized = skill.lower()
    if normalized not in ("reading", "listening"):
        raise HTTPException(status_code=404, detail=f"No prepared {normalized} activity set is available.")
    return {
        "activities": [
            {key: value for key, value in item.items() if key != "answer"}
            for item in ACTIVITIES[normalized]
        ]
    }


@app.post("/api/activities/answer")
def submit_answer(payload: AnswerRequest) -> dict[str, Any]:
    match = next(
        ((skill, item) for skill, items in ACTIVITIES.items() for item in items if item["id"] == payload.activity_id),
        None,
    )
    if not match:
        raise HTTPException(status_code=404, detail="Activity not found.")
    skill, activity = match
    correct = payload.answer.strip().casefold() == activity["answer"].casefold()
    with connect() as db:
        db.execute(
            "INSERT INTO activity_answers(skill, activity_id, answer, correct, created_at) VALUES (?, ?, ?, ?, ?)",
            (skill, activity["id"], payload.answer.strip(), int(correct), NOW()),
        )
    return {"correct": correct, "explanation": activity["explanation"]}


def deserialize_question(row: sqlite3.Row) -> dict[str, Any]:
    data = {
        "id": row["id"],
        "skill": row["skill"],
        "task_type": row["task_type"],
        "difficulty": row["difficulty"],
        "prompt": row["prompt"],
        "content": json.loads(row["content_json"]),
        "answer_options": json.loads(row["answer_options_json"]) if row["answer_options_json"] else None,
        "answer_key": json.loads(row["answer_key_json"]) if row["answer_key_json"] else None,
        "accepted_answers": json.loads(row["accepted_answers_json"]) if row["accepted_answers_json"] else [],
        "explanation": row["explanation"],
        "distractor_explanations": json.loads(row["distractor_explanations_json"]) if row["distractor_explanations_json"] else {},
        "rubric": json.loads(row["rubric_json"]),
        "model_answers": json.loads(row["model_answers_json"]),
        "media": json.loads(row["media_json"]),
        "metadata": json.loads(row["metadata_json"]),
        "lifecycle_status": row["lifecycle_status"],
        "version": row["version"],
        "source": row["source"],
        "created_at": row["created_at"],
        "verified_at": row["verified_at"],
    }
    return data


def deserialize_public_question(row: sqlite3.Row) -> dict[str, Any]:
    full = deserialize_question(row)
    for key in ("answer_key", "accepted_answers", "distractor_explanations"):
        full.pop(key, None)
    metadata = dict(full.get("metadata") or {})
    metadata.pop("answer_key", None)
    metadata.pop("accepted_answers", None)
    full["metadata"] = metadata
    return full


@app.get("/api/questions/summary")
def get_question_summary() -> dict[str, Any]:
    with connect() as db:
        return question_summary(db)


@app.get("/api/questions")
def list_questions(
    skill: str | None = None,
    task_type: str | None = None,
    difficulty: str | None = None,
    limit: int = 20,
    offset: int = 0,
    include_unreviewed: bool = True,
) -> dict[str, Any]:
    if limit < 1 or limit > 100:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 100.")
    clauses: list[str] = (
        ["lifecycle_status IN ('approved', 'automatically_validated')"]
        if include_unreviewed
        else ["lifecycle_status = 'approved'"]
    )
    params: list[Any] = []
    if skill:
        clauses.append("skill = ?")
        params.append(skill.capitalize())
    if task_type:
        clauses.append("task_type = ?")
        params.append(task_type)
    if difficulty:
        clauses.append("difficulty = ?")
        params.append(difficulty)
    where = " AND ".join(clauses)
    with connect() as db:
        total = db.execute(f"SELECT COUNT(*) FROM practice_questions WHERE {where}", params).fetchone()[0]
        rows = db.execute(
            f"""SELECT * FROM practice_questions WHERE {where}
                ORDER BY task_type, difficulty, id LIMIT ? OFFSET ?""",
            [*params, limit, offset],
        ).fetchall()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [deserialize_public_question(row) for row in rows],
    }


@app.get("/api/questions/quality/report")
def get_question_quality_report_early() -> dict[str, Any]:
    with connect() as db:
        return quality_report(db)


@app.get("/api/questions/quality/export")
def export_question_quality_report_early() -> dict[str, Any]:
    with connect() as db:
        report = quality_report(db)
        rows = [
            dict(row)
            for row in db.execute(
                """SELECT id, skill, task_type, difficulty, lifecycle_status, prompt,
                          explanation, metadata_json FROM practice_questions
                   ORDER BY skill, task_type, id"""
            )
        ]
    return {"report": report, "csv_rows": rows}


@app.get("/api/questions/{question_id}")
def get_question(question_id: str) -> dict[str, Any]:
    with connect() as db:
        row = db.execute(
            "SELECT * FROM practice_questions WHERE id = ? AND lifecycle_status IN ('approved','automatically_validated')",
            (question_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Approved question not found.")
    return deserialize_public_question(row)


@app.get("/api/questions/{question_id}/review")
def get_question_for_review(
    question_id: str,
    reviewer_name: str = Depends(require_reviewer),
) -> dict[str, Any]:
    with connect() as db:
        row = db.execute(
            "SELECT * FROM practice_questions WHERE id=?",
            (question_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Question not found.")
    return deserialize_question(row)


@app.post("/api/questions/{question_id}/review")
def review_question(
    question_id: str,
    payload: QuestionReviewRequest,
    reviewer_name: str = Depends(require_reviewer),
) -> dict[str, Any]:
    if payload.lifecycle_status in {"rejected", "retired", "revision_required"} and not payload.reviewer_note.strip():
        raise HTTPException(status_code=422, detail="A reviewer reason is required for rejected, retired, or revision-required questions.")
    with connect() as db:
        row = db.execute("SELECT id, lifecycle_status, metadata_json, version FROM practice_questions WHERE id=?", (question_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Question not found.")
        metadata = json.loads(row["metadata_json"])
        metadata["review_status"] = payload.lifecycle_status
        metadata["review_note"] = payload.reviewer_note.strip()
        metadata["reviewed_at"] = NOW()
        metadata["reviewed_by"] = reviewer_name
        db.execute(
            "UPDATE practice_questions SET lifecycle_status=?, metadata_json=? WHERE id=?",
            (payload.lifecycle_status, json.dumps(metadata, ensure_ascii=False), question_id),
        )
        db.execute(
            """INSERT INTO question_review_history
               (question_id, previous_status, lifecycle_status, reviewer_name, reviewer_note, recorded_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                question_id,
                row["lifecycle_status"],
                payload.lifecycle_status,
                reviewer_name,
                payload.reviewer_note.strip(),
                NOW(),
            ),
        )
        db.execute(
            """INSERT INTO question_versions
               (question_id, version, snapshot_json, change_reason, recorded_at)
               VALUES (?, ?, ?, ?, ?)""",
            (
                question_id,
                row["version"],
                json.dumps({
                    "lifecycle_status": payload.lifecycle_status,
                    "metadata": metadata,
                }, ensure_ascii=False),
                f"Review decision: {payload.lifecycle_status}",
                NOW(),
            ),
        )
    return {"id": question_id, "lifecycle_status": payload.lifecycle_status, "reviewer": reviewer_name}


@app.get("/api/questions/{question_id}/review-history")
def get_question_review_history(
    question_id: str,
    reviewer_name: str = Depends(require_reviewer),
) -> dict[str, Any]:
    with connect() as db:
        if not db.execute("SELECT 1 FROM practice_questions WHERE id=?", (question_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Question not found.")
        history = [dict(row) for row in db.execute(
            """SELECT previous_status, lifecycle_status, reviewer_name, reviewer_note, recorded_at
               FROM question_review_history WHERE question_id=? ORDER BY recorded_at DESC""",
            (question_id,),
        )]
        versions = [dict(row) for row in db.execute(
            """SELECT version, snapshot_json, change_reason, recorded_at
               FROM question_versions WHERE question_id=? ORDER BY recorded_at DESC""",
            (question_id,),
        )]
    return {"question_id": question_id, "history": history, "versions": versions}




@app.post("/api/questions/{question_id}/evaluate")
def evaluate_question(question_id: str, payload: QuestionAnswerRequest) -> dict[str, Any]:
    with connect() as db:
        row = db.execute(
            "SELECT * FROM practice_questions WHERE id = ? AND lifecycle_status IN ('approved','automatically_validated')",
            (question_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Approved question not found.")
    question = deserialize_question(row)
    if question["skill"] in {"Reading", "Listening"}:
        result = evaluate_objective(question, payload.answer)
    else:
        raise HTTPException(
            status_code=422,
            detail="Open-ended questions require the dedicated writing or speaking assessment endpoint.",
        )
    with connect() as db:
        db.execute(
            """INSERT INTO activity_answers(skill, activity_id, answer, correct, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (
                question["skill"].lower(),
                question_id,
                json.dumps(payload.answer, ensure_ascii=False),
                int(result["correct"]),
                NOW(),
            ),
        )
        db.execute(
            """INSERT INTO learner_task_stats(skill, task_type, difficulty, attempts, correct, average_score, updated_at)
               VALUES (?, ?, ?, 1, ?, ?, ?)
               ON CONFLICT(skill, task_type, difficulty) DO UPDATE SET
                 attempts=learner_task_stats.attempts+1,
                 correct=learner_task_stats.correct+excluded.correct,
                 average_score=(learner_task_stats.average_score*learner_task_stats.attempts+excluded.average_score)/(learner_task_stats.attempts+1),
                 updated_at=excluded.updated_at
            """,
            (
                question["skill"].lower(),
                question["task_type"],
                question["difficulty"],
                int(result["correct"]),
                result["score"] / 100,
                NOW(),
            ),
        )
    return {**result, "question": {"id": question_id, "task_type": question["task_type"], "difficulty": question["difficulty"]}}


@app.get("/api/adaptive/recommendations")
def adaptive_recommendations() -> dict[str, Any]:
    with connect() as db:
        weak = db.execute(
            """SELECT skill, task_type, difficulty, attempts, correct,
                      average_score
               FROM learner_task_stats
               ORDER BY average_score ASC, attempts DESC LIMIT 8"""
        ).fetchall()
        unanswered = db.execute(
            """SELECT skill, task_type, difficulty, COUNT(*) AS count
               FROM practice_questions
               WHERE lifecycle_status IN ('approved','automatically_validated')
               GROUP BY skill, task_type, difficulty"""
        ).fetchall()
    recommendations = [
        {
            "skill": row["skill"].capitalize(),
            "task_type": row["task_type"],
            "difficulty": row["difficulty"],
            "reason": "Lowest recorded practice accuracy",
            "attempts": row["attempts"],
            "average_score": round(row["average_score"] * 100),
        }
        for row in weak
    ]
    if not recommendations:
        recommendations = [
            {
                "skill": row["skill"].capitalize(),
                "task_type": row["task_type"],
                "difficulty": row["difficulty"],
                "reason": "No recorded result; start with a representative item",
                "attempts": 0,
                "average_score": None,
            }
            for row in unanswered[:8]
        ]
    return {
        "method": "Transparent rule-based selection using recent task/difficulty accuracy",
        "not_proprietary_adaptive": True,
        "recommendations": recommendations,
    }


@app.get("/api/audio-assets")
def list_audio_assets() -> dict[str, Any]:
    with connect() as db:
        rows = [dict(row) for row in db.execute(
            "SELECT id, reference, file_path, format, duration_seconds, voice_metadata_json, provenance, license_note, status, created_at FROM audio_assets ORDER BY created_at DESC"
        )]
    return {
        "assets": [
            {
                **row,
                "voice_metadata": json.loads(row.pop("voice_metadata_json")) if row.get("voice_metadata_json") else {},
            }
            for row in rows
        ]
    }


@app.post("/api/audio-assets")
def register_audio_asset(
    payload: AudioAssetRequest,
    reviewer_name: str = Depends(require_reviewer),
) -> dict[str, Any]:
    with connect() as db:
        db.execute(
            """INSERT INTO audio_assets
               (id, reference, file_path, format, duration_seconds, voice_metadata_json, provenance, license_note, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'review_required', ?)
               ON CONFLICT(id) DO UPDATE SET
                 reference=excluded.reference,
                 file_path=excluded.file_path,
                 format=excluded.format,
                 duration_seconds=excluded.duration_seconds,
                 voice_metadata_json=excluded.voice_metadata_json,
                 provenance=excluded.provenance,
                 license_note=excluded.license_note,
                 status='review_required'
            """,
            (
                payload.id,
                payload.reference,
                payload.file_path,
                payload.format,
                payload.duration_seconds,
                json.dumps(payload.voice_metadata),
                payload.provenance,
                payload.license_note,
                NOW(),
            ),
        )
    return {"id": payload.id, "status": "review_required"}


@app.get("/api/test-blueprints")
def list_test_blueprints() -> dict[str, Any]:
    with connect() as db:
        rows = [dict(row) for row in db.execute(
            "SELECT id, name, kind, blueprint_json, version, status, created_at FROM test_blueprints ORDER BY name"
        )]
    return {
        "blueprints": [
            {
                "id": row["id"],
                "name": row["name"],
                "kind": row["kind"],
                "blueprint": json.loads(row["blueprint_json"]),
                "version": row["version"],
                "status": row["status"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]
    }


@app.post("/api/mock/sessions")
def create_mock_session(payload: MockSessionRequest) -> dict[str, Any]:
    clauses = ["lifecycle_status IN ('approved','automatically_validated')"]
    params: list[Any] = []
    if payload.skill:
        clauses.append("skill = ?")
        params.append(payload.skill.capitalize())
    if payload.task_type:
        clauses.append("task_type = ?")
        params.append(payload.task_type)
    if payload.difficulty:
        clauses.append("difficulty = ?")
        params.append(payload.difficulty)
    where = " AND ".join(clauses)
    with connect() as db:
        rows = db.execute(
            f"""SELECT id, skill, task_type, difficulty FROM practice_questions
                WHERE {where}
                ORDER BY RANDOM() LIMIT ?""",
            [*params, payload.item_count],
        ).fetchall()
        if len(rows) < payload.item_count:
            raise HTTPException(
                status_code=409,
                detail=f"Only {len(rows)} approved questions match this mock session configuration.",
            )
    session_id = str(uuid.uuid4())
    question_ids = [row["id"] for row in rows]
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=60)).isoformat(timespec="seconds")
    with connect() as db:
        db.execute(
            """INSERT INTO mock_sessions
               (id, mode, status, skill, difficulty, question_ids_json, answers_json, started_at, completed_at, expires_at)
               VALUES (?, ?, 'in_progress', ?, ?, ?, '[]', ?, NULL, ?)""",
            (
                session_id,
                payload.mode,
                payload.skill,
                payload.difficulty,
                json.dumps(question_ids),
                NOW(),
                expires_at,
            ),
        )
    return {
        "id": session_id,
        "mode": payload.mode,
        "status": "in_progress",
        "item_count": len(question_ids),
        "expires_at": expires_at,
        "question_ids": question_ids,
    }


@app.get("/api/mock/sessions/{session_id}")
def get_mock_session(session_id: str) -> dict[str, Any]:
    with connect() as db:
        session = db.execute("SELECT * FROM mock_sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Mock session not found.")
        responses = [dict(row) for row in db.execute(
            "SELECT question_id, answer_json, score, correct, feedback_json, submitted_at FROM mock_responses WHERE session_id=? ORDER BY submitted_at",
            (session_id,),
        )]
    question_ids = json.loads(session["question_ids_json"])
    return {
        "id": session["id"],
        "mode": session["mode"],
        "status": session["status"],
        "skill": session["skill"],
        "difficulty": session["difficulty"],
        "question_ids": question_ids,
        "answered_question_ids": [row["question_id"] for row in responses],
        "responses": responses,
        "started_at": session["started_at"],
        "completed_at": session["completed_at"],
        "expires_at": session["expires_at"],
    }


@app.post("/api/mock/sessions/{session_id}/submit")
def submit_mock_response(session_id: str, payload: MockResponseRequest) -> dict[str, Any]:
    with connect() as db:
        session = db.execute("SELECT * FROM mock_sessions WHERE id = ?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Mock session not found.")
        if session["status"] != "in_progress":
            raise HTTPException(status_code=409, detail="Mock session is no longer in progress.")
        question_ids = json.loads(session["question_ids_json"])
        if payload.question_id not in question_ids:
            raise HTTPException(status_code=422, detail="Question does not belong to this mock session.")
        existing = db.execute(
            "SELECT id FROM mock_responses WHERE session_id=? AND question_id=?",
            (session_id, payload.question_id),
        ).fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="This question has already been submitted.")
        row = db.execute(
            "SELECT * FROM practice_questions WHERE id=? AND lifecycle_status IN ('approved','automatically_validated')",
            (payload.question_id,),
        ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Approved question not found.")
    question = deserialize_question(row)
    if question["skill"] in {"Reading", "Listening"}:
        feedback = evaluate_objective(question, payload.answer)
        score = feedback["score"]
        correct = feedback["correct"]
    else:
        feedback = {
            "correct": None,
            "score": None,
            "learner_answer": payload.answer,
            "model_answers": question["model_answers"],
            "rubric": question["rubric"],
            "explanation": "Open-ended feedback requires the dedicated writing or speaking assessment after audio/text processing.",
            "official_equivalence": False,
        }
        score = None
        correct = None
    with connect() as db:
        db.execute(
            """INSERT INTO mock_responses
               (id, session_id, question_id, answer_json, score, correct, feedback_json, submitted_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(uuid.uuid4()),
                session_id,
                payload.question_id,
                json.dumps(payload.answer, ensure_ascii=False),
                score,
                None if correct is None else int(correct),
                json.dumps(feedback, ensure_ascii=False),
                NOW(),
            ),
        )
        if question["skill"] in {"Reading", "Listening"}:
            db.execute(
                """INSERT INTO learner_task_stats(skill, task_type, difficulty, attempts, correct, average_score, updated_at)
                   VALUES (?, ?, ?, 1, ?, ?, ?)
                   ON CONFLICT(skill, task_type, difficulty) DO UPDATE SET
                     attempts=learner_task_stats.attempts+1,
                     correct=learner_task_stats.correct+excluded.correct,
                     average_score=(learner_task_stats.average_score*learner_task_stats.attempts+excluded.average_score)/(learner_task_stats.attempts+1),
                     updated_at=excluded.updated_at
                """,
                (
                    question["skill"].lower(),
                    question["task_type"],
                    question["difficulty"],
                    int(correct),
                    (score or 0) / 100,
                    NOW(),
                ),
            )
    if session["mode"] == "practice":
        response_feedback = feedback
    else:
        response_feedback = {
            "saved": True,
            "message": "Mock test mode does not reveal answers until the session is completed.",
        }
    return {"session_id": session_id, "feedback": response_feedback}


@app.post("/api/mock/sessions/{session_id}/complete")
def complete_mock_session(session_id: str) -> dict[str, Any]:
    with connect() as db:
        session = db.execute("SELECT * FROM mock_sessions WHERE id=?", (session_id,)).fetchone()
        if not session:
            raise HTTPException(status_code=404, detail="Mock session not found.")
        responses = [dict(row) for row in db.execute(
            "SELECT * FROM mock_responses WHERE session_id=?",
            (session_id,),
        )]
        question_ids = json.loads(session["question_ids_json"])
        if session["status"] == "in_progress":
            db.execute(
                "UPDATE mock_sessions SET status='completed', completed_at=? WHERE id=?",
                (NOW(), session_id),
            )
    objective = [row for row in responses if row["score"] is not None]
    average = round(sum((row["score"] or 0) for row in objective) / max(1, len(objective))) if objective else None
    correct_count = sum(row["correct"] or 0 for row in objective)
    return {
        "id": session_id,
        "status": "completed",
        "completed_questions": len(responses),
        "total_questions": len(question_ids),
        "objective_average": average,
        "objective_correct": correct_count,
        "objective_attempted": len(objective),
        "note": "Internal practice results only; not an official DET score or calibrated estimate.",
        "responses": [json.loads(row["feedback_json"]) for row in responses],
    }


@app.post("/api/writing/assess")
async def assess_writing(payload: WritingRequest) -> dict[str, Any]:
    if model_requested():
        prompt = (
            "Evaluate this advanced English learner's DET-style practice writing. Provide JSON only with keys "
            "corrected_version, advanced_version, model_answer, metrics (array of {dimension,score,note}), issues "
            "(array of {category,excerpt,explanation,suggestion}), strengths, recommendations, practice_score. "
            "Preserve the learner's meaning; do not invent facts or add arguments. Only list issues whose excerpt "
            "is an exact substring of the submitted text. Use a rubric from 0 to 100 only as an approximate "
            "AI-generated practice judgment, not a calibrated measure or DET score. Be specific and supportive. "
            "Use American English. Text:\n"
            + payload.text
        )
        content = await call_language_model(
            [
                {"role": "system", "content": "You are a careful English writing tutor. Never claim an unofficial result is an official DET score."},
                {"role": "user", "content": prompt},
            ]
        )
        try:
            feedback = json.loads(content)
        except json.JSONDecodeError as error:
            raise HTTPException(status_code=502, detail="The configured writing provider returned invalid JSON.") from error
        feedback = validate_language_model_feedback(feedback, payload.text)
        feedback["provider"] = "configured_language_model"
        feedback["label"] = "AI-generated practice feedback · approximate, not calibrated or an official DET score"
    else:
        feedback = calculate_writing_feedback(payload.text)
    submission_id = str(uuid.uuid4())
    with connect() as db:
        db.execute(
            """INSERT INTO writing_submissions
               (id, original_text, corrected_text, advanced_text, practice_score, feedback_json, provider, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                submission_id,
                payload.text,
                feedback["corrected_version"],
                feedback["advanced_version"],
                feedback.get("practice_score"),
                json.dumps(feedback),
                feedback["provider"],
                NOW(),
            ),
        )
    return {**feedback, "submission_id": submission_id, "created_at": NOW()}


@app.post("/api/speaking/analyze")
async def save_speaking_recording(
    audio: Annotated[UploadFile, File()],
    transcript: Annotated[str, Form(max_length=12000)] = "",
    duration_seconds: Annotated[float, Form(ge=0, le=90)] = 0,
    segments_json: Annotated[str, Form(max_length=12000)] = '{"segments":[]}',
    expected_text: Annotated[str, Form(max_length=1200)] = "",
    allow_cloud_assessment: Annotated[bool, Form()] = False,
) -> dict[str, Any]:
    suffix = Path(audio.filename or "").suffix.lower()
    if suffix not in {".webm", ".wav", ".mp3", ".m4a", ".ogg"}:
        raise HTTPException(status_code=415, detail="Unsupported audio format.")
    try:
        segments = SpeechSegmentBatch.model_validate_json(segments_json).segments
    except ValueError as error:
        raise HTTPException(status_code=422, detail="Speech recognition segments are invalid.") from error
    if allow_cloud_assessment and not pronunciation_assessment_configured():
        raise HTTPException(
            status_code=503,
            detail="Azure Speech is not configured. Add AZURE_SPEECH_KEY and AZURE_SPEECH_REGION to the backend .env file.",
        )
    if allow_cloud_assessment and not speech_sdk_available():
        raise HTTPException(status_code=503, detail="Azure Speech SDK is not available in this installation.")
    if allow_cloud_assessment and suffix != ".wav":
        raise HTTPException(status_code=415, detail="Azure assessment requires the app's WAV/PCM recording format.")
    if allow_cloud_assessment and duration_seconds > 30:
        raise HTTPException(status_code=422, detail="Azure assessment is limited to 30-second single-utterance recordings.")
    feedback = build_speaking_feedback(transcript, duration_seconds, segments, expected_text)
    RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4()}{suffix}"
    path = RECORDINGS_DIR / filename
    size = 0
    try:
        with path.open("wb") as target:
            while chunk := await audio.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_AUDIO_BYTES:
                    raise HTTPException(status_code=413, detail="Recording exceeds the 20 MB limit.")
                target.write(chunk)
        if allow_cloud_assessment:
            speech_feedback = await anyio.to_thread.run_sync(
                assess_pronunciation_with_azure,
                path,
                expected_text,
            )
            feedback = build_speaking_feedback(
                speech_feedback["transcript"],
                duration_seconds,
                segments,
                expected_text,
            )
            feedback.update(speech_feedback)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    finally:
        await audio.close()
    with connect() as db:
        db.execute(
            """INSERT INTO recordings
               (id, path, bytes, created_at, transcript, fluency_score, feedback_json)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                filename.rsplit(".", 1)[0],
                str(path),
                size,
                NOW(),
                feedback["transcript"],
                feedback["practice_score"],
                json.dumps(feedback),
            ),
        )
    return {
        "recording_id": filename.rsplit(".", 1)[0],
        "bytes": size,
        **feedback,
        "message": (
            "Recording and Azure Speech pronunciation assessment saved."
            if allow_cloud_assessment
            else "Recording saved with transcript timing signals only; no pronunciation score was produced."
        ),
    }


@app.get("/api/history")
def get_history() -> dict[str, Any]:
    with connect() as db:
        writing = [
            {
                "id": row["id"],
                "text": row["original_text"],
                "practice_score": row["practice_score"] if row["provider"] == "configured_language_model" else None,
                "provider": row["provider"],
                "created_at": row["created_at"],
                "feedback": json.loads(row["feedback_json"]),
            }
            for row in db.execute("SELECT * FROM writing_submissions ORDER BY created_at DESC LIMIT 100")
        ]
        answers = [dict(row) for row in db.execute("SELECT * FROM activity_answers ORDER BY created_at DESC LIMIT 100")]
        recordings = [
            {
                "id": row["id"],
                "bytes": row["bytes"],
                "created_at": row["created_at"],
                "transcript": row["transcript"],
                "practice_score": None,
                "feedback": json.loads(row["feedback_json"]) if row["feedback_json"] else None,
            }
            for row in db.execute("SELECT * FROM recordings ORDER BY created_at DESC LIMIT 100")
        ]
        messages = [dict(row) for row in db.execute("SELECT * FROM tutor_messages ORDER BY id DESC LIMIT 50")]
    return {"writing": writing, "activity_answers": answers, "recordings": recordings, "tutor_messages": list(reversed(messages))}


@app.get("/api/assessments")
def get_assessments() -> dict[str, Any]:
    with connect() as db:
        assessments = [
            {
                "id": row["id"],
                "skill": "Writing",
                "score": row["practice_score"] if row["provider"] == "configured_language_model" else None,
                "kind": (
                    "AI-generated writing practice rubric"
                    if row["provider"] == "configured_language_model"
                    else "rule-based writing corrections; unscored"
                ),
                "note": (
                    "Approximate AI-generated rubric; not validated or DET-calibrated."
                    if row["provider"] == "configured_language_model"
                    else "Selected correction rules only; no proficiency score."
                ),
                "created_at": row["created_at"],
            }
            for row in db.execute(
                "SELECT id, practice_score, provider, created_at FROM writing_submissions ORDER BY created_at DESC LIMIT 100"
            )
        ]
        assessments.extend(
            {
                "id": f"{row['skill']}-{row['day']}",
                "skill": row["skill"].capitalize(),
                "score": row["score"],
                "kind": "timed multiple-choice practice",
                "note": f"{row['answers']} item(s); practice accuracy, not a proficiency assessment",
                "created_at": row["day"],
            }
            for row in db.execute(
                """SELECT skill, date(created_at) AS day, ROUND(AVG(correct) * 100) AS score, COUNT(*) AS answers
                   FROM activity_answers GROUP BY skill, date(created_at) ORDER BY day DESC LIMIT 100"""
            )
        )
        for row in db.execute(
            "SELECT id, fluency_score, feedback_json, created_at FROM recordings ORDER BY created_at DESC LIMIT 100"
        ):
            feedback = json.loads(row["feedback_json"]) if row["feedback_json"] else {}
            azure_assessment = feedback.get("provider") == "azure_speech_pronunciation_assessment"
            assessments.append(
                {
                    "id": row["id"],
                    "skill": "Speaking",
                    "score": feedback.get("pronunciation_score") if azure_assessment else None,
                    "kind": (
                        "Azure Speech pronunciation practice"
                        if azure_assessment
                        else "transcript timing signals; unscored"
                    ),
                    "note": (
                        "Azure model output; reference-dependent and not a DET or certified score."
                        if azure_assessment
                        else "Timing only. No pronunciation score was produced."
                    ),
                    "created_at": row["created_at"],
                }
            )
    assessments.sort(key=lambda result: result["created_at"], reverse=True)
    return {"assessments": assessments, "det_score_estimate": None}


@app.delete("/api/privacy/practice-data")
def delete_practice_data(payload: PracticeDataDeletionRequest) -> dict[str, Any]:
    if payload.confirmation != "DELETE MY PRACTICE DATA":
        raise HTTPException(
            status_code=422,
            detail='Type "DELETE MY PRACTICE DATA" to confirm this irreversible action.',
        )
    deleted_recordings = 0
    with connect() as db:
        recording_paths = [row["path"] for row in db.execute("SELECT path FROM recordings")]
        db.execute("DELETE FROM writing_submissions")
        db.execute("DELETE FROM activity_answers")
        db.execute("DELETE FROM assessments")
        db.execute("DELETE FROM recordings")
        db.execute("DELETE FROM tutor_messages")
        db.execute("DELETE FROM mock_responses")
        db.execute("DELETE FROM mock_sessions")
        db.execute("DELETE FROM learner_task_stats")
        db.execute("DELETE FROM learner_mistakes")
        db.execute("DELETE FROM study_plans")
        db.execute("DELETE FROM diagnostic_sessions")
    for stored_path in recording_paths:
        path = Path(stored_path)
        if path.is_file():
            path.unlink(missing_ok=True)
            deleted_recordings += 1
    return {
        "deleted": True,
        "deleted_recordings": deleted_recordings,
        "preserved": ["learner profile", "question bank", "question lifecycle"],
    }


@app.post("/api/tutor/chat")
async def tutor_chat(payload: TutorRequest) -> dict[str, str]:
    with connect() as db:
        prior = db.execute("SELECT role, content FROM tutor_messages ORDER BY id DESC LIMIT 12").fetchall()
        profile = db.execute("SELECT proficiency, target_score, exam_date FROM profile WHERE id = 1").fetchone()
        recent_writing = db.execute(
            "SELECT feedback_json FROM writing_submissions ORDER BY created_at DESC LIMIT 3"
        ).fetchall()
        incorrect_answers = db.execute(
            "SELECT skill, activity_id FROM activity_answers WHERE correct = 0 ORDER BY created_at DESC LIMIT 8"
        ).fetchall()
    recurring_notes: list[str] = []
    for row in recent_writing:
        feedback = json.loads(row["feedback_json"])
        recurring_notes.extend(issue["category"] for issue in feedback.get("issues", []))
    pattern_summary = ", ".join(sorted(set(recurring_notes))) or "No recurring writing pattern recorded yet."
    listening_or_reading_errors = ", ".join(
        f"{row['skill']}: {row['activity_id']}" for row in incorrect_answers
    ) or "No incorrect reading/listening answers recorded yet."
    messages = [
        {
            "role": "system",
            "content": (
                "You are a patient, precise American English tutor for an upper-B2/C1 learner preparing for the DET. "
                "Use the learner's question and previous conversation to explain corrections and assign focused practice. "
                "Do not promise an exam score or claim your estimates are official. Learner profile: "
                f"self-reported {profile['proficiency']}, target {profile['target_score']}, exam date {profile['exam_date']}. "
                f"Observed writing patterns: {pattern_summary}. Recent incorrect practice items: {listening_or_reading_errors}."
            ),
        },
        *[{"role": row["role"], "content": row["content"]} for row in reversed(prior)],
        {"role": "user", "content": payload.message},
    ]
    if model_requested():
        reply = await call_language_model(messages)
        provider = "configured_language_model"
    else:
        reply = generate_local_tutor_reply(
            payload.message,
            profile,
            pattern_summary,
            listening_or_reading_errors,
            recent_writing,
        )
        provider = "offline_tutor"
    with connect() as db:
        db.execute("INSERT INTO tutor_messages(role, content, created_at) VALUES ('user', ?, ?)", (payload.message, NOW()))
        db.execute("INSERT INTO tutor_messages(role, content, created_at) VALUES ('assistant', ?, ?)", (reply, NOW()))
    return {"reply": reply, "provider": provider}


@app.get("/api/tutor/history")
def tutor_history() -> dict[str, Any]:
    with connect() as db:
        messages = [dict(row) for row in db.execute("SELECT role, content, created_at FROM tutor_messages ORDER BY id DESC LIMIT 50")]
    return {
        "messages": list(reversed(messages)),
        "language_model_configured": model_configured(),
        "offline_tutor_available": True,
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
