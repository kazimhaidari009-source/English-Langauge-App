# AI Evaluation Guide

## Current evaluation methods

- Writing can call a configured local Ollama or OpenAI-compatible provider. Without a selected provider/credentials, the application uses limited deterministic correction rules and withholds numerical score claims.
- Speaking can store a recording and analyze opt-in browser transcript/timing signals. Optional Azure Speech output is a model assessment, not a human-validated pronunciation score.
- Tutor responses may be deterministic offline guidance or configured model output; the interface/API reports the provider path.
- Provider errors are surfaced rather than silently converted into successful scored results.

These are formative learning aids. There is no validated DET conversion or benchmark evidence supporting a claim of scoring accuracy.

## Required benchmark before score claims

1. Obtain explicit consent and anonymize writing/speaking responses.
2. Freeze rubric, prompt, provider, and model version for each comparison.
3. Create annotation guidelines and obtain independent qualified ratings on each benchmark response.
4. Measure reviewer agreement before treating human labels as a reference standard.
5. Compare model and human scores by dimension, response group, and relevant language backgrounds.
6. Report sample size, uncertainty intervals, mean absolute error, correlation, appropriate ICC/weighted kappa, score bias, and error distributions.
7. Keep failed or low-evidence outputs unscored and explain why.
8. Preserve model/provider, rubric, modality/evidence, timestamp, and processing errors for every evaluation.

Do not fabricate benchmark examples, infer pronunciation quality from a transcript alone, penalize legitimate accent variation, or label synthetic-only comparisons as human validation.
