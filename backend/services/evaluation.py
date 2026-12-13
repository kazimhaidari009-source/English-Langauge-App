from __future__ import annotations

import difflib
import re
import unicodedata
from typing import Any


def normalize_answer(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).casefold().strip()
    text = re.sub(r"[\u2018\u2019']", "", text)
    text = re.sub(r"[\"“”]", "", text)
    text = re.sub(r"[^\w\s'-]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for row_index, char_a in enumerate(a, start=1):
        current = [row_index]
        for column_index, char_b in enumerate(b, start=1):
            current.append(min(
                current[-1] + 1,
                previous[column_index] + 1,
                previous[column_index - 1] + (char_a != char_b),
            ))
        previous = current
    return previous[-1]


def token_alignment(reference: str, learner: str) -> dict[str, Any]:
    reference_tokens = normalize_answer(reference).split()
    learner_tokens = normalize_answer(learner).split()
    matcher = difflib.SequenceMatcher(a=reference_tokens, b=learner_tokens)
    missing: list[str] = []
    substituted: list[dict[str, str]] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "delete":
            missing.extend(reference_tokens[i1:i2])
        elif tag == "replace":
            if i2 - i1 == j2 - j1:
                substituted.extend(
                    {"reference": reference_tokens[index], "learner": learner_tokens[j1 + offset]}
                    for offset, index in enumerate(range(i1, i2))
                )
            else:
                missing.extend(reference_tokens[i1:i2])
    spelling_errors = [
        {"reference": reference_word, "learner": learner_word}
        for reference_word in reference_tokens
        for learner_word in learner_tokens
        if normalize_answer(reference_word) != normalize_answer(learner_word)
        and levenshtein(normalize_answer(reference_word), normalize_answer(learner_word)) <= 2
    ][:12]
    matched = sum(len(block) for block in matcher.get_matching_blocks())
    accuracy = round(100 * matched / max(1, len(reference_tokens)))
    return {
        "accuracy_percent": accuracy,
        "missing_words": missing[:30],
        "substituted_words": substituted[:30],
        "spelling_errors": spelling_errors,
    }


def evaluate_objective(question: dict[str, Any], answer: Any) -> dict[str, Any]:
    task_type = question["task_type"]
    key = question.get("answer_key")
    alternatives = question.get("accepted_answers") or []
    content = question.get("content") or {}

    if task_type == "Read and Select":
        selected = answer if isinstance(answer, list) else str(answer).split("||")
        normalized_selected = {normalize_answer(str(value)) for value in selected}
        normalized_accepted = {normalize_answer(str(value)) for value in ([key] if isinstance(key, str) else key or []) + alternatives}
        correct = bool(normalized_selected) and normalized_selected.issubset(normalized_accepted)
        wrong = sorted(normalized_selected - normalized_accepted)
        score = round(100 * len(normalized_selected & normalized_accepted) / max(1, len(normalized_accepted))) if correct else 0
        return {
            "correct": correct,
            "score": score,
            "learner_answer": selected,
            "correct_answer": [key] if isinstance(key, str) else key,
            "accepted_answers": alternatives,
            "missing_selections": sorted(normalized_accepted - normalized_selected),
            "incorrect_selections": wrong,
            "explanation": question["explanation"],
            "distractor_explanations": question.get("distractor_explanations") or {},
            "follow_up": "Review collocation and word recognition; repeat a similar set.",
        }

    learner = normalize_answer(str(answer))
    expected_values = [normalize_answer(str(value)) for value in ([key] if isinstance(key, str) else key or []) + alternatives]
    exact = learner in expected_values

    if task_type in {"Listen and Type", "Listen and Complete"}:
        reference = str(key or "")
        alignment = token_alignment(reference, str(answer))
        score = 100 if exact else max(0, alignment["accuracy_percent"])
        correct = exact
        details = alignment
    else:
        score = 100 if exact else 0
        correct = exact
        details = {}
        if not exact:
            distance = min((levenshtein(learner, value) for value in expected_values), default=999)
            if distance <= 2:
                details["near_match"] = True
                details["character_distance"] = distance

    return {
        "correct": correct,
        "score": score,
        "learner_answer": str(answer),
        "correct_answer": key,
        "accepted_answers": alternatives,
        "explanation": question["explanation"],
        "distractor_explanations": question.get("distractor_explanations") or {},
        "alignment": details,
        "follow_up": (
            "Repeat the listening passage and read it aloud slowly."
            if question["skill"] == "Listening"
            else "Review the grammar or context rule and write one new example."
        ),
    }
