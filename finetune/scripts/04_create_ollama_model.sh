#!/bin/zsh
# Package a model for Ollama so AIRA can use it (same chat TEMPLATE and parameters as AIRA's base qwen3:8b).
#
#   finetune/scripts/04_create_ollama_model.sh finetuned   # base + trained LoRA adapter  -> aira-med-qwen3:8b
#   finetune/scripts/04_create_ollama_model.sh baseline    # base WITHOUT adapter, same route -> qwen3-mlx-base:8b
#
# Route (Ollama 0.34 no longer loads LoRA adapters, so the adapter is merged into the weights):
#   MLX 4-bit base (+ adapter) --mlx_lm.fuse/convert --dequantize--> bf16 HF folder
#   --03_hf_to_gguf.py--> F16 GGUF --llama-quantize Q4_K_M--> GGUF --ollama create (base Modelfile)--> Ollama model
# The "baseline" goes through exactly the same steps, so an evaluation compares the effect of fine-tuning only.
set -e
cd "${0:A:h}/.."
MODE="${1:-finetuned}"
ADAPTER="${ADAPTER:-adapters/aira-med-qwen3-8b}"
if [[ "$MODE" == "finetuned" ]]; then NAME="aira-med-qwen3:8b"; WORK="models/aira-med"; else NAME="qwen3-mlx-base:8b"; WORK="models/qwen3-mlx-base"; fi
mkdir -p models runs

echo "1/4 Merging weights (de-quantized bf16)…"
rm -rf "$WORK-hf"
if [[ "$MODE" == "finetuned" ]]; then
  .venv/bin/mlx_lm.fuse --model models/Qwen3-8B-4bit --adapter-path "$ADAPTER" --save-path "$WORK-hf" --dequantize
else
  .venv/bin/mlx_lm.convert --hf-path models/Qwen3-8B-4bit --mlx-path "$WORK-hf" --dequantize
fi

echo "2/4 Converting to GGUF (F16) and checking it against the official Qwen3 GGUF…"
BASE_BLOB=$(ollama show qwen3:8b --modelfile | awk '/^FROM /{print $2; exit}')
rm -f "$WORK-f16.gguf"
.venv/bin/python scripts/03_hf_to_gguf.py "$WORK-hf" "$WORK-f16.gguf" --compare "$BASE_BLOB"

echo "3/4 Quantizing to Q4_K_M (same format as the base model)…"
llama-quantize "$WORK-f16.gguf" "$WORK-q4km.gguf" Q4_K_M > "runs/quantize_$MODE.log" 2>&1
rm -rf "$WORK-hf" "$WORK-f16.gguf"   # large intermediates (~31 GB) no longer needed

echo "4/4 Creating Ollama model '$NAME' with the base model's TEMPLATE and parameters…"
ollama show qwen3:8b --modelfile | sed -E "s|^FROM .*|FROM $(pwd)/$WORK-q4km.gguf|" > "$WORK.Modelfile"
ollama create "$NAME" -f "$WORK.Modelfile"
echo "Done: $NAME.  To use it in AIRA set AIRA_LLM_MODEL=$NAME in backend/.env and restart AIRA."
