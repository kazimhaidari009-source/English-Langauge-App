# Content Quality Guide

## Current baseline

The question bank is generated deterministically and contains 1,000 records. Seed metadata says `automatically_validated`; the current test verifies that there are 0 `approved` and 1,000 `automatically_validated` records. The generator and quality report do not constitute human editorial review.

`quality_report` checks limited structure, normalized exact prompt duplicates, answer-key presence for objective items, and listening media references. It does not detect semantic duplicates, grammatical errors, ambiguous prompts, incorrect keys, weak distractors, difficulty misclassification, cultural bias, or licensing violations. “Passing” means passing those limited checks only.

## Editorial review checklist

For each versioned item, a reviewer should record:

1. Clear learning objective, target skill/subskill, and intended proficiency range.
2. Natural, grammatical prompt and instructions with a single defensible interpretation.
3. Correct answer and all accepted alternatives; distractors must be plausible but clearly incorrect, with a rationale.
4. Appropriate task format, response controls, time requirement, and scoring approach.
5. Evidence-based difficulty rationale rather than vocabulary-count alone.
6. Inclusive context without unnecessary cultural knowledge or stereotypes.
7. Originality, source/provenance, media rights, and any required attribution.
8. Reviewer decision, server-recorded reviewer identity, date, and actionable editorial note.

Reject/retire/revision-required decisions require a reason. Automated checks may assist triage but cannot approve an item.

## Safe release state

Generated content remains `automatically_validated` until an authorized human review changes its lifecycle. The reviewer token currently provides one local editorial credential, not independent review assignments or reviewer agreement measurement. No content should be represented as human-reviewed unless its audit history supports that statement.

## Future audit/report requirements

Add separate checks for semantic near-duplicates, answer-key verification, grammar/naturalness, distractor quality, bias, unsupported media references, licensing, and review status. Keep every finding traceable to item ID and version. Do not convert an automated “pass” count into a quality certification.
