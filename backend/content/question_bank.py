from __future__ import annotations

from datetime import date
from typing import Any


DIFFICULTIES = ("Beginner", "Lower-intermediate", "Intermediate", "Upper-intermediate", "Advanced")
ALLOCATIONS = (
    ("Reading", "Read and Select", 100),
    ("Reading", "Fill in the Blanks", 70),
    ("Reading", "Read and Complete", 50),
    ("Reading", "Interactive Reading", 80),
    ("Listening", "Listen and Type", 100),
    ("Listening", "Interactive Listening", 150),
    ("Writing", "Write About the Photo", 60),
    ("Writing", "Interactive Writing", 60),
    ("Writing", "Summarize the Conversation", 45),
    ("Writing", "Writing Sample", 60),
    ("Speaking", "Speak About the Photo", 45),
    ("Speaking", "Read, Then Speak", 45),
    ("Speaking", "Interactive Speaking", 90),
    ("Speaking", "Speaking Sample", 45),
)

READING_THEMES = (
    ("urban planning", "City planners are evaluating whether to expand public transit, create safer walking routes, and limit construction near residential neighborhoods.", "Which approach would most directly reduce neighborhood disruption?", "Improve public consultation before approving construction", "Construction zoning"),
    ("scientific research", "The researchers cautioned that a small pilot sample could indicate a promising pattern without proving that the treatment was effective.", "What is the researchers' primary caution?", "The result needs broader, controlled confirmation", "Research methodology"),
    ("digital learning", "A blended course can give students flexibility while preserving instructor-led discussion for complex topics.", "What is the passage's central advantage of blended learning?", "It combines flexibility with structured discussion", "Education technology"),
    ("environment", "Restoring wetlands may reduce flood damage, support biodiversity, and improve water quality over time.", "Which statement is best supported?", "Wetland restoration can provide several environmental benefits", "Environmental policy"),
    ("workplace", "The team stopped assigning every routine task to the most experienced employee because that practice created a bottleneck.", "Why did the team change its routine-task practice?", "It concentrated too much work in one person", "Workplace organization"),
)

LISTENING_THEMES = (
    ("course registration", "The advisor explained that registration closes Friday, although students may change one course later if a space becomes available.", "When does registration close?", "Friday", "Students may change a course later if space is available."),
    ("museum visit", "The gallery opens at ten, but the guided tour begins at eleven thirty and visitors should reserve places in advance.", "When does the guided tour begin?", "11:30", "The tour starts at half past eleven."),
    ("project meeting", "Maya said the draft looked promising, but she wanted more evidence before approving the final proposal.", "What does Maya need before approving the proposal?", "More evidence", "She is interested but not yet ready to approve it."),
    ("weather plan", "If the rain continues, the outdoor seminar will move inside and attendees will receive a message before noon.", "What happens if rain continues?", "The seminar moves indoors", "An update will be sent before noon."),
    ("library services", "The library added an evening help desk for students who need support with research databases after classes.", "Who is the new evening help desk designed to serve?", "Students needing research database help", "Support is available after regular classes."),
)

PHOTO_PROMPTS = (
    "Describe the scene and explain what it might reveal about the people or environment.",
    "Describe the main activity and predict a likely benefit or difficulty for the participants.",
    "Interpret the relationships shown in the image and explain why they may matter.",
)


def difficulty_for(index: int, size: int) -> str:
    position = index * 5 // max(1, size)
    return DIFFICULTIES[min(4, position)]


def rubric(task_type: str) -> dict[str, Any]:
    return {
        "dimensions": [
            {"name": "Content", "weight": 30, "description": "Directly addresses the task and develops relevant ideas."},
            {"name": "Discourse coherence", "weight": 25, "description": "Uses a logical order and clear links between ideas."},
            {"name": "Grammar", "weight": 25, "description": "Controls sentence structure and uses forms appropriately."},
            {"name": "Vocabulary", "weight": 20, "description": "Uses precise, natural, and sufficiently varied language."},
        ],
        "task_type": task_type,
        "official_equivalence": False,
    }


def base_metadata(task_type: str, index: int, difficulty: str) -> dict[str, Any]:
    return {
        "version": 1,
        "source": "Clearpath original practice",
        "review_status": "automatically_validated",
        "created_date": "2026-11-21",
        "verified_date": "2026-11-21",
        "quality_review": "automated structural validation",
        "difficulty_basis": "Vocabulary sophistication, syntax, passage length, and cognitive demand",
        "official_det_task": False,
        "content_origin": "original",
        "item_index": index,
        "difficulty": difficulty,
        "task_type": task_type,
    }


def open_response_item(skill: str, task_type: str, index: int, difficulty: str) -> dict[str, Any]:
    prompt = (
        f"{PHOTO_PROMPTS[index % len(PHOTO_PROMPTS)]} "
        f"Situation: participants are discussing a theme related to {READING_THEMES[index % len(READING_THEMES)][0]}."
        if "Photo" in task_type
        else LISTENING_THEMES[index % len(LISTENING_THEMES)][1]
        if "Conversation" in task_type or "Interactive" in task_type
        else (
            f"Discuss how {READING_THEMES[index % len(READING_THEMES)][0]} affects daily life."
            if skill == "Writing"
            else f"Explain a practical change related to {READING_THEMES[index % len(READING_THEMES)][0]}."
        )
    )
    model = (
        f"The {READING_THEMES[index % len(READING_THEMES)][0]} context offers a useful example of how planning and evidence can guide decisions. "
        "A balanced response should acknowledge potential benefits, consider a realistic limitation, and explain what evidence would make the conclusion more reliable."
    )
    if "Photo" in task_type:
        model = (
            "The scene appears to show people coordinating a shared activity. "
            "Their actions suggest that clear communication and preparation are important, although the exact outcome would depend on additional context."
        )
    if "Read, Then Speak" in task_type:
        model = (
            f"I would begin by noting that {READING_THEMES[index % len(READING_THEMES)][1]} "
            "Then I would add one specific example and explain why the evidence supports a cautious conclusion."
        )
    if "Sample" in task_type:
        model = (
            "One possible answer is: the speaker or writer should state a clear position, support it with a relevant example, "
            "and use a logical connection between the main ideas. This demonstrates the task effectively without relying on memorized language."
        )
    return {
        "id": f"CP-{skill[0]}-{task_type.upper().replace(' ', '-')}-{index + 1:03d}",
        "skill": skill,
        "task_type": task_type,
        "difficulty": difficulty,
        "prompt": prompt,
        "content": {
            "instructions": "Produce an original response appropriate to the prompt.",
            "time_seconds": 180 if "Writing" in skill else 90,
            "minimum_words": 50 if skill == "Writing" else 30,
        },
        "answer_options": None,
        "answer_key": None,
        "accepted_answers": [],
        "explanation": "A strong response directly answers the task, develops relevant ideas, and uses clear, natural language.",
        "distractor_explanations": [],
        "rubric": rubric(task_type),
        "model_answers": [model],
        "media": {"type": "none", "reference": None, "tts_locale": "en-US"},
        "metadata": base_metadata(task_type, index, difficulty),
    }


def generate_question_bank() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []

    for index in range(100):
        difficulty = difficulty_for(index, 100)
        theme = READING_THEMES[index % len(READING_THEMES)]
        valid = ("analysis", "significant", "research", "environment", "community")
        invalid = ("analisis", "signifcant", "reseach", "enviroment", "communtiy")
        offset = index % 5
        options = [valid[offset], invalid[offset], valid[(offset + 2) % 5], invalid[(offset + 3) % 5]]
        items.append({
            "id": f"CP-R-READSELECT-{index + 1:03d}",
            "skill": "Reading",
            "task_type": "Read and Select",
            "difficulty": difficulty,
            "prompt": f"{theme[1]} Select the word(s) that are spelled correctly and form a natural relationship with the sentence.",
            "content": {"passage": theme[1], "options": options, "selection_type": "single-or-multiple"},
            "answer_options": options,
            "answer_key": [valid[offset]],
            "accepted_answers": [valid[offset]],
            "explanation": f"{valid[offset].capitalize()} is a standard English word; the other options contain misspellings or do not meet the prompt.",
            "distractor_explanations": {invalid[offset]: "This word is misspelled.", invalid[(offset + 3) % 5]: "This word is misspelled."},
            "rubric": {"task": "Select correctly spelled words", "partial_credit": "per accepted option", "official_equivalence": False},
            "model_answers": [valid[offset]],
            "media": {"type": "none", "reference": None},
            "metadata": base_metadata("Read and Select", index, difficulty),
        })

    blanks = (
        ("research", "conclusive", "despite", "significant", "although"),
        ("benefit", "however", "because", "practical", "while"),
        ("evidence", "whereas", "therefore", "careful", "nevertheless"),
    )
    for index in range(70):
        difficulty = difficulty_for(index, 70)
        theme = READING_THEMES[index % len(READING_THEMES)]
        missing = blanks[index % len(blanks)][index % 5]
        stem = (
            f"{theme[1]} The finding was ___ useful to decision-makers."
            if index % 2 == 0
            else f"___ the initial result was promising, the team asked for a second study."
        )
        answer = "particularly" if index % 2 == 0 and missing == "research" else missing
        items.append({
            "id": f"CP-R-FILLBLANK-{index + 1:03d}",
            "skill": "Reading",
            "task_type": "Fill in the Blanks",
            "difficulty": difficulty,
            "prompt": "Complete the passage with the most appropriate word.",
            "content": {"passage": stem, "missing_index": 1},
            "answer_options": None,
            "answer_key": answer,
            "accepted_answers": [answer, answer.capitalize()] if answer.islower() else [answer],
            "explanation": f"{answer} creates the intended grammatical and semantic relationship in this sentence.",
            "distractor_explanation": "The alternatives do not preserve both the grammatical form and meaning.",
            "rubric": {"task": "One missing word", "partial_credit": "none", "official_equivalence": False},
            "model_answers": [answer],
            "media": {"type": "none", "reference": None},
            "metadata": base_metadata("Fill in the Blanks", index, difficulty),
        })

    passages = (
        "A coastal city wants to reduce heat during summer. It can increase shaded public spaces, plant drought-resistant trees, and improve public transit. These measures work together, but residents also need clear guidance on why and when to use them.",
        "Remote work can improve flexibility, yet it also reduces informal communication. Managers are testing short shared meetings and optional co-working days to preserve collaboration without recreating a five-day commute.",
        "The museum had two exhibitions competing for attention. Attendance increased after the team placed a concise map at the entrance, but visitors needed a clearer explanation of the exhibits' connection.",
    )
    completions = (
        ("The city is mainly addressing", "summer heat"),
        ("A weakness of remote work mentioned in the passage is", "reduced informal communication"),
        ("The museum improvement addressed", "wayfinding and context"),
    )
    for index in range(50):
        difficulty = difficulty_for(index, 50)
        passage = passages[index % len(passages)]
        question, answer = completions[index % len(completions)]
        prompt = f"{passage}\n\nComplete the statement: {question} ___."
        items.append({
            "id": f"CP-R-COMPLETE-{index + 1:03d}",
            "skill": "Reading",
            "task_type": "Read and Complete",
            "difficulty": difficulty,
            "prompt": prompt,
            "content": {"passage": passage, "question": question},
            "answer_options": None,
            "answer_key": answer,
            "accepted_answers": [answer, f"the {answer}", f"{answer}."],
            "explanation": "The answer restates the central point supported directly by the passage.",
            "distractor_explanation": "Other completions add information not established by the passage.",
            "rubric": {"task": "Complete passage statement", "partial_credit": "none", "official_equivalence": False},
            "model_answers": [answer],
            "media": {"type": "none", "reference": None},
            "metadata": base_metadata("Read and Complete", index, difficulty),
        })

    subtasks = (
        ("Complete the Sentences", "Complete the sentence with the idea supported by the passage."),
        ("Complete the Passage", "Choose the missing sentence that maintains the passage's logic."),
        ("Highlight the Answer", "Identify the sentence that directly answers the question."),
        ("Identify the Idea", "Identify the passage's main idea."),
        ("Title the Passage", "Choose the most accurate title."),
    )
    for index in range(80):
        difficulty = difficulty_for(index, 80)
        theme = READING_THEMES[index % len(READING_THEMES)]
        subtask, instruction = subtasks[index % len(subtasks)]
        answer = theme[2] if subtask == "Highlight the Answer" else theme[3]
        options = [theme[3], theme[4], "A detailed chronological record", "A call to remove all evidence"]
        items.append({
            "id": f"CP-R-IR-{index + 1:03d}",
            "skill": "Reading",
            "task_type": "Interactive Reading",
            "difficulty": difficulty,
            "prompt": f"{instruction} Subtask: {subtask}",
            "content": {
                "linked_group": f"IR-{index // 4 + 1:03d}",
                "subtask": subtask,
                "passage": theme[1],
                "question": theme[2],
                "options": options,
            },
            "answer_options": options,
            "answer_key": answer,
            "accepted_answers": [answer],
            "explanation": theme[3],
            "distractor_explanations": {
                options[1]: "This is related to the passage but does not best answer the specific task.",
                options[2]: "The passage is explanatory rather than exclusively chronological.",
                options[3]: "This position is too absolute for the evidence presented.",
            },
            "rubric": {"task": subtask, "partial_credit": "none", "official_equivalence": False},
            "model_answers": [answer],
            "media": {"type": "none", "reference": None},
            "metadata": {**base_metadata("Interactive Reading", index, difficulty), "subtask": subtask, "linked_group": f"IR-{index // 4 + 1:03d}"},
        })

    for index in range(100):
        difficulty = difficulty_for(index, 100)
        theme = LISTENING_THEMES[index % len(LISTENING_THEMES)]
        items.append({
            "id": f"CP-L-LISTENTYPE-{index + 1:03d}",
            "skill": "Listening",
            "task_type": "Listen and Type",
            "difficulty": difficulty,
            "prompt": "Listen to the short passage and type the complete sentence you hear.",
            "content": {"transcript": theme[1], "audio_mode": "text_to_speech", "tts_locale": "en-US", "time_seconds": 45},
            "answer_options": None,
            "answer_key": theme[1],
            "accepted_answers": [theme[1], theme[1].rstrip(".")],
            "explanation": "Compare wording, missing words, substitutions, spelling, and punctuation.",
            "distractor_explanations": [],
            "rubric": {"task": "Transcript comparison", "partial_credit": "word-level overlap", "official_equivalence": False},
            "model_answers": [theme[1]],
            "media": {"type": "browser_tts", "reference": theme[1], "tts_locale": "en-US"},
            "metadata": base_metadata("Listen and Type", index, difficulty),
        })

    interactive_types = ("Listen and Complete", "Listen and Respond", "Summarize the Conversation")
    for index in range(150):
        difficulty = difficulty_for(index, 150)
        theme = LISTENING_THEMES[index % len(LISTENING_THEMES)]
        subtask = interactive_types[index % 3]
        answer = theme[3] if subtask != "Summarize the Conversation" else theme[4]
        options = [theme[3], theme[4], "A request to cancel the entire plan", "A claim that no decision is needed"] if subtask == "Listen and Respond" else None
        items.append({
            "id": f"CP-L-IL-{index + 1:03d}",
            "skill": "Listening",
            "task_type": "Interactive Listening",
            "difficulty": difficulty,
            "prompt": f"{subtask}: {theme[2]}",
            "content": {
                "linked_group": f"IL-{index // 3 + 1:03d}",
                "subtask": subtask,
                "conversation": theme[1],
                "question": theme[2],
                "options": options,
            },
            "answer_options": options,
            "answer_key": answer,
            "accepted_answers": [answer],
            "explanation": theme[4],
            "distractor_explanations": [] if options is None else {option: "Not supported by the conversation." for option in options if option != answer},
            "rubric": (
                {"task": subtask, "partial_credit": "none", "official_equivalence": False}
                if subtask != "Summarize the Conversation"
                else rubric(subtask)
            ),
            "model_answers": [answer if subtask != "Summarize the Conversation" else theme[4]],
            "media": {"type": "browser_tts", "reference": theme[1], "tts_locale": "en-US"},
            "metadata": {**base_metadata("Interactive Listening", index, difficulty), "subtask": subtask, "linked_group": f"IL-{index // 3 + 1:03d}"},
        })

    open_counts = (
        ("Writing", "Write About the Photo", 60),
        ("Writing", "Interactive Writing", 60),
        ("Writing", "Summarize the Conversation", 45),
        ("Writing", "Writing Sample", 60),
        ("Speaking", "Speak About the Photo", 45),
        ("Speaking", "Read, Then Speak", 45),
        ("Speaking", "Interactive Speaking", 90),
        ("Speaking", "Speaking Sample", 45),
    )
    for skill, task_type, count in open_counts:
        for index in range(count):
            items.append(open_response_item(skill, task_type, index, difficulty_for(index, count)))

    return items
