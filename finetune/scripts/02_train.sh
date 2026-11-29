#!/bin/zsh
# Train the AIRA medical LoRA adapter (QLoRA on Qwen3-8B-4bit) with Apple MLX-LM.
# Usage:  finetune/scripts/02_train.sh [extra mlx_lm.lora args, e.g. --iters 5 for a smoke test]
# Tip: free memory first — stop AIRA and unload Ollama models (this script does the latter).
set -e
cd "${0:A:h}/.."
mkdir -p runs adapters
curl -s -m 3 localhost:11434/api/generate -d '{"model":"qwen3:8b","keep_alive":0}' >/dev/null 2>&1 || true
LOG="runs/train_$(date +%Y%m%d_%H%M%S).log"
echo "Training… log: finetune/$LOG"
.venv/bin/python scripts/train_launcher.py --config "${CONFIG:-config/lora_qwen3_8b.yaml}" "$@" 2>&1 | tee "$LOG"
