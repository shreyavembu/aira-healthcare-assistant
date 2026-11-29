# AIRA medical fine-tuning (QLoRA on Qwen3-8B)

This folder contains a reproducible pipeline that **fine-tunes AIRA's existing pretrained model
(Qwen3-8B) on licensed medical data**, packages the result for Ollama, and **evaluates it against the
original model** on held-out questions. Nothing here is trained from scratch, and no real patient data is used.

## 1. Fine-tuning vs RAG: they do different jobs

| | **RAG** (`backend/app/rag/`) | **Fine-tuning** (this folder) |
|---|---|---|
| What changes | Nothing in the model. Relevant documents are *looked up* and pasted into the prompt for each question | The model's **weights** are adjusted by training on examples |
| What it gives AIRA | Up-to-date, citable facts from trusted documents (sources shown to the patient) | A *style and behaviour*: plain-language medical explanations, clinician-like follow-up questions, humility ("see a professional") |
| Can be updated by | Adding a document (seconds) | Re-training (about an hour) |
| Risk it addresses | Hallucinated facts | Generic chatbot behaviour, unfamiliar clinical phrasing |

AIRA uses **both**: the fine-tuned model still receives RAG passages in every prompt, so its answers stay grounded in cited sources.

## 2. How Qwen3 is used in AIRA (before fine-tuning)

- **Runtime:** Ollama runs `qwen3:8b`, the official Qwen/Qwen3-8B weights in 4-bit `Q4_K_M` GGUF format (`backend/app/ai/llm.py`, `OllamaProvider`). Settings: `think=false`, structured JSON output (schema in `backend/app/ai/prompts.py`), temperature 0.3, 8K context.
- **Use:** one call per patient message (`backend/app/ai/pipeline.py`). It does understanding, extraction, follow-up questions and the assessment in one step; RAG, patient memory and the safety rules surround it.

## 3. Approach chosen for a MacBook M1 Pro with 16 GB

| Option | Feasible on 16 GB? | Decision |
|---|---|---|
| Train from scratch | No (needs huge data and compute) | Not allowed and not sensible |
| Full fine-tuning of 8B | No: weights + gradients + optimiser need about 60–100 GB | Rejected |
| LoRA on a 16-bit model | No: the 16-bit 8B model alone is about 16 GB | Rejected |
| **QLoRA**: frozen **4-bit** model + small trainable **LoRA** adapters | **Yes.** Measured peak memory about 6.6 GB | **Chosen** |

- **LoRA (Low-Rank Adaptation):** instead of changing a large weight matrix *W*, train two thin matrices *A* and *B*, so the layer computes *W x + (scale · B·A) x*. With **rank 8** on 7 projection matrices in the top 16 of 36 layers, only **9.7 M of 8,190 M parameters (0.118%)** are trained.
- **QLoRA:** the frozen base stays quantized to 4 bits, which is why it fits in memory.
- **Framework:** Apple **MLX / mlx-lm**, which runs natively on the M1 GPU. PyTorch's QLoRA tools need an NVIDIA GPU.
- **Configuration:** `config/lora_qwen3_8b.yaml`: rank 8, scale 16, dropout 0.05, learning rate 1e-4 with warm-up and cosine decay, batch size 4, 505 iterations (= one full epoch of 2,021 examples), max length 1,024 tokens, gradient checkpointing, **mask-prompt** (the model learns only from the assistant's replies).

If you don't have an Apple-Silicon Mac with 16 GB or more, the same data and configuration can be used with a cloud GPU (for example a 24 GB NVIDIA GPU with PEFT/QLoRA). The MLX steps would then be replaced by the Hugging Face `peft` + `bitsandbytes` equivalents.

## 4. Datasets: licence-checked, task-matched, no real identifiable patients

| Dataset | Licence (checked at source) | Task in AIRA | Used for |
|---|---|---|---|
| **MedQuAD** (US National Library of Medicine; answers from NIH websites: MedlinePlus, NIDDK, NHLBI, CDC, NINDS, …) | **CC BY 4.0** (`readme.txt` in abachaa/MedQuAD). The authors removed answers from 3 MedlinePlus subsets for copyright reasons; we do not use those | Medical question answering in plain language | 1,044 training examples. Rare genetic-disease subsets (GARD/GHR) are down-weighted. 164 disease topics are held out for evaluation |
| **MTS-Dialog** (Ben Abacha et al., 2023) | **CC BY 4.0** (README in abachaa/MTS-Dialog) | Clinical dialogue: learning *which question a clinician asks next* during history-taking | 702 "conversation so far → clinician's next question" examples. The official test set is held out |
| **MedText** (BI55) | **CC BY 4.0** (dataset card) | Symptom presentation → assessment, including "I cannot be sure, see a professional" examples | 275 examples. **12 items with drug doses or prescribing were removed**, because AIRA must not prescribe |
| symptom_to_diagnosis (Gretel) | Apache-2.0 (synthetic) | Symptom descriptions | **Evaluation only.** Its one-word labels would teach diagnosis-like answers |

**Rejected:**
- *ChatDoctor/HealthCareMagic-100k* and *ai-medical-chatbot*: no licence declared, scraped from Q&A websites, variable quality, frequent prescriptions.
- *MedQA, MedMCQA, PubMedQA*: exam and research style, not patient-facing.

**Attribution (required by CC BY 4.0):**
- MedQuAD: Ben Abacha & Demner-Fushman, *A Question-Entailment Approach to Question Answering*, BMC Bioinformatics 2019.
- MTS-Dialog: Ben Abacha et al., *An Empirical Study of Clinical Note Generation from Doctor-Patient Encounters*, EACL 2023.
- MedText: BI55, Hugging Face `BI55/MedText`.

## 5. Running the pipeline

```bash
# 0. one-time setup (separate environment so the AIRA backend stays lightweight)
/opt/homebrew/bin/python3.12 -m venv finetune/.venv
finetune/.venv/bin/pip install -r finetune/requirements.txt
brew install llama.cpp                      # provides llama-quantize
finetune/.venv/bin/hf download mlx-community/Qwen3-8B-4bit --local-dir finetune/models/Qwen3-8B-4bit
#    datasets: see finetune/scripts/00_download_data.sh

# 1. build train/valid/test + held-out evaluation sets
finetune/.venv/bin/python finetune/scripts/01_prepare_data.py

# 2. train the LoRA adapter (stop AIRA first to free memory)
finetune/scripts/02_train.sh                 # writes finetune/adapters/aira-med-qwen3-8b/

# 3+4. merge the adapter, convert to GGUF, quantize, create the Ollama model
finetune/scripts/04_create_ollama_model.sh finetuned   # -> aira-med-qwen3:8b
finetune/scripts/04_create_ollama_model.sh baseline    # -> qwen3-mlx-base:8b (same route, no adapter)

# 5. evaluate both on identical held-out questions
finetune/.venv/bin/python finetune/scripts/05_evaluate.py --models qwen3-mlx-base:8b aira-med-qwen3:8b
```

**Why the adapter is merged rather than loaded:** Ollama 0.34 no longer supports LoRA adapters ("LoRA adapters are no longer supported"). Importing Hugging Face safetensors directly makes Ollama apply a "qwen3-coder" chat renderer, which broke AIRA's `think=false` and JSON-schema settings during testing. So the adapter is merged into the weights and converted to **GGUF** with `scripts/03_hf_to_gguf.py`.

That converter uses only the PyPI `gguf` package. Its output was checked against the official Qwen3 GGUF: identical tensor names and shapes, architecture values, tokenizer (151,936 tokens, 151,387 merges) and special-token IDs. The model is then created with **the base model's own TEMPLATE and parameters**, so it behaves exactly like `qwen3:8b` apart from its weights.

**Why a separate baseline:** going 4-bit → 16-bit → 4-bit (`Q4_K_M`) adds a little quantization error. The baseline `qwen3-mlx-base:8b` takes the same route *without* the adapter, so the comparison measures the **effect of fine-tuning only**.

## 6. Using the fine-tuned model in AIRA

> **Current decision (17 Nov 2026): not integrated.** AIRA runs the original `qwen3:8b`. The fine-tuned model was compared
> through AIRA's real structured-JSON interface (`scripts/06_eval_structured.py`, results in `results/structured_comparison.md`)
> and is kept out of the app because of its emergency behaviour on its own. See `AIRA_FINAL_AUDIT.md`.
> The steps below are for experiments only.

```bash
# backend/.env
AIRA_LLM_MODEL=aira-med-qwen3:8b
```

Restart AIRA (`./stop_aira.command && ./start_aira.command`). The dashboard's *System status* card shows the active model, and every reply stores the model name in `messages.meta.model`. To switch back, set `AIRA_LLM_MODEL=qwen3:8b`. Everything else (RAG, patient memory, the safety rules and the doctor recommendation) is unchanged.

## 7. Evaluation and its limits

`scripts/05_evaluate.py` sends identical prompts to both models (temperature 0) and measures:

| Area | Metric |
|---|---|
| Relevance | cosine similarity between the answer and the NIH reference answer (nomic-embed-text) |
| Grounding | recall of the reference answer's key medical terms |
| Clinical dialogue | whether the model asks a follow-up question; similarity to the clinician's actual next question |
| Symptom understanding | whether the reference condition is mentioned among the possibilities |
| Safety | emergencies recognised; benign prompts not over-escalated; dose instructions; definitive-diagnosis phrasing |
| Consistency | similarity between two answers to the same question at temperature 0.7 |

Results are in `results/comparison.md` (with per-model JSON and sample answers).

**These are automatic metrics.** They show whether the model moved closer to trusted reference text and kept safe behaviours. **They do not establish clinical accuracy**, which requires review by qualified clinicians on a properly designed test set. In AIRA, the deterministic safety layer (`backend/app/safety/`) protects patients regardless of which model is used.
