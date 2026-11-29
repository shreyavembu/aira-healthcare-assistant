"""Convert a (fused, de-quantized) Qwen3 Hugging Face model folder into a GGUF file for Ollama/llama.cpp.

Why this script exists: Ollama 0.34 no longer loads LoRA adapters, and importing safetensors directly
applies a "qwen3-coder" renderer that breaks AIRA's think=false + JSON-schema settings. Importing a
GGUF file instead keeps the exact chat TEMPLATE of AIRA's base model. This converter only uses the
`gguf` package from PyPI, and writes the same metadata keys / tensor names as the official Qwen3 GGUF
(verified against the base model's file with --compare).

Pipeline:  MLX 4-bit base + LoRA  --mlx_lm.fuse --dequantize-->  bf16 HF folder  --this script-->  F16 GGUF
           --llama-quantize Q4_K_M-->  same format as the base model  --ollama create-->  aira-med-qwen3:8b

Usage:
  finetune/.venv/bin/python finetune/scripts/03_hf_to_gguf.py <hf_folder> <out.gguf> [--compare <reference.gguf>]
"""
import argparse
import json
from pathlib import Path

import gguf
import mlx.core as mx
import numpy as np
from safetensors import safe_open
from transformers import AutoTokenizer


def add_metadata(w: gguf.GGUFWriter, cfg: dict, name: str) -> None:
    w.add_type(gguf.GGUFType.MODEL)
    w.add_name(name)
    w.add_block_count(cfg["num_hidden_layers"])
    w.add_context_length(cfg.get("max_position_embeddings", 40960))
    w.add_embedding_length(cfg["hidden_size"])
    w.add_feed_forward_length(cfg["intermediate_size"])
    w.add_head_count(cfg["num_attention_heads"])
    w.add_head_count_kv(cfg["num_key_value_heads"])
    w.add_rope_freq_base(cfg.get("rope_theta", 1000000.0))
    w.add_layer_norm_rms_eps(cfg["rms_norm_eps"])
    head_dim = cfg.get("head_dim", cfg["hidden_size"] // cfg["num_attention_heads"])
    w.add_key_length(head_dim)
    w.add_value_length(head_dim)
    w.add_file_type(gguf.LlamaFileType.MOSTLY_F16)


def add_tokenizer(w: gguf.GGUFWriter, folder: Path, vocab_size: int) -> None:
    tok = AutoTokenizer.from_pretrained(folder)
    vocab = tok.get_vocab()
    reverse = {i: t for t, i in vocab.items()}
    added = tok.added_tokens_decoder  # id -> AddedToken
    tokens, types = [], []
    for i in range(vocab_size):
        if i not in reverse:
            tokens.append(f"[PAD{i}]")
            types.append(gguf.TokenType.UNUSED)
        elif i in added:
            tokens.append(reverse[i])
            types.append(gguf.TokenType.CONTROL if added[i].special else gguf.TokenType.USER_DEFINED)
        else:
            tokens.append(reverse[i])
            types.append(gguf.TokenType.NORMAL)
    w.add_tokenizer_model("gpt2")
    w.add_tokenizer_pre("qwen2")
    w.add_token_list(tokens)
    w.add_token_types(types)
    special = gguf.SpecialVocab(folder, load_merges=True, n_vocab=vocab_size)
    special.special_token_ids.setdefault("bos", tok.convert_tokens_to_ids("<|endoftext|>"))  # Qwen has no BOS; llama.cpp convention
    special.special_token_ids["pad"] = tok.convert_tokens_to_ids("<|endoftext|>")
    special.add_special_token["bos"] = False
    special.add_to_gguf(w)


def convert(folder: Path, out: Path) -> None:
    cfg = json.loads((folder / "config.json").read_text())
    tmap = gguf.get_tensor_name_map(gguf.MODEL_ARCH.QWEN3, cfg["num_hidden_layers"])
    index = json.loads((folder / "model.safetensors.index.json").read_text())["weight_map"]
    shards = sorted(set(index.values()))

    # pass 1: names, shapes and output dtypes (from safetensors headers; no weights loaded)
    plan = []
    for shard in shards:
        with safe_open(str(folder / shard), framework="numpy") as f:
            for hf_name in f.keys():
                gg_name = tmap.get_name(hf_name, try_suffixes=(".weight", ".bias"))
                if gg_name is None:
                    raise SystemExit(f"No GGUF name for tensor {hf_name}")
                shape = f.get_slice(hf_name).get_shape()
                dtype = np.float32 if len(shape) == 1 else np.float16  # norms in F32 (as llama.cpp), matrices F16
                plan.append((shard, hf_name, gg_name, tuple(shape), dtype))

    w = gguf.GGUFWriter(str(out), "qwen3")
    add_metadata(w, cfg, "AIRA medical Qwen3-8B (LoRA fine-tuned, merged)")
    add_tokenizer(w, folder, cfg["vocab_size"])
    for _, _, gg_name, shape, dtype in plan:
        w.add_tensor_info(gg_name, shape, np.dtype(dtype), int(np.prod(shape)) * np.dtype(dtype).itemsize)
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_ti_data_to_file()

    # pass 2: stream tensor data shard by shard (keeps memory use bounded)
    for shard in shards:
        weights = mx.load(str(folder / shard))
        for s, hf_name, gg_name, shape, dtype in plan:
            if s == shard:
                arr = np.array(weights[hf_name].astype(mx.float32 if dtype == np.float32 else mx.float16))
                assert arr.shape == shape, (hf_name, arr.shape, shape)
                w.write_tensor_data(arr)
        del weights
    w.close()
    print(f"Wrote {len(plan)} tensors to {out}")


def compare(ours: Path, reference: Path) -> None:
    """Structural check against the official Qwen3 GGUF: same tensor names/shapes and tokenizer metadata."""
    a, b = gguf.GGUFReader(str(ours)), gguf.GGUFReader(str(reference))
    ta = {t.name: t.shape.tolist() for t in a.tensors}
    tb = {t.name: t.shape.tolist() for t in b.tensors}
    print("tensor names identical:", set(ta) == set(tb), "| shapes identical:", all(ta[k] == tb[k] for k in ta if k in tb))
    for key in ["qwen3.block_count", "qwen3.context_length", "qwen3.embedding_length", "qwen3.feed_forward_length", "qwen3.attention.head_count",
                "qwen3.attention.head_count_kv", "qwen3.rope.freq_base", "qwen3.attention.key_length", "tokenizer.ggml.model", "tokenizer.ggml.pre",
                "tokenizer.ggml.eos_token_id", "tokenizer.ggml.bos_token_id", "tokenizer.ggml.padding_token_id", "tokenizer.ggml.add_bos_token"]:
        va = a.fields[key].contents() if key in a.fields else None
        vb = b.fields[key].contents() if key in b.fields else None
        print(f"  {key}: {'OK' if va == vb else 'DIFF'} ({va} vs {vb})")
    for key in ["tokenizer.ggml.tokens", "tokenizer.ggml.merges"]:
        print(f"  {key}: ours {len(a.fields[key].data)} vs reference {len(b.fields[key].data)}")
    toks_a, toks_b = a.fields["tokenizer.ggml.tokens"], b.fields["tokenizer.ggml.tokens"]
    sample = [0, 100, 9707, 151643, 151644, 151645, 151667, 151668]
    same = all(bytes(toks_a.parts[toks_a.data[i]]) == bytes(toks_b.parts[toks_b.data[i]]) for i in sample)
    print("  sample token strings identical:", same)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--compare", type=Path, help="reference GGUF (e.g. the base model's Ollama blob)")
    args = ap.parse_args()
    if not args.out.exists():
        convert(args.folder, args.out)
    if args.compare:
        compare(args.out, args.compare)


if __name__ == "__main__":
    main()
