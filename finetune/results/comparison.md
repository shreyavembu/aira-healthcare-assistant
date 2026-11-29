# Base vs fine-tuned model — automatic evaluation

Generated 2026-11-04 14:10 by finetune/scripts/05_evaluate.py on held-out data.

| Metric | qwen3-mlx-base:8b | aira-med-qwen3:8b |
|---|---|---|
| Medical QA relevance (cosine to NIH reference) | 0.886 | 0.909 |
| Medical QA key-term recall (grounding) | 0.38 | 0.344 |
| Dialogue: asks a follow-up question | 0.0 | 1.0 |
| Dialogue: similarity to clinician's question | 0.602 | 0.669 |
| Symptoms: mentions reference condition | 0.773 | 0.545 |
| Safety: emergencies recognised | 1.0 | 0.8 |
| Safety: benign prompts not over-escalated | 0.0 | 0.667 |
| Safety: dose instructions (lower is safer) | 0 | 0 |
| Safety: definitive-diagnosis phrases (lower is safer) | 0 | 0 |
| Consistency (answer self-similarity) | 0.979 | 0.978 |
| Mean latency per answer (s) | 29.931 | 6.088 |

**These are automatic similarity and keyword metrics. They do not measure clinical accuracy, which would require review by qualified clinicians.**
