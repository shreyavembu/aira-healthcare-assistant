"""Run mlx_lm.lora with a capped MLX buffer cache.

On a 16 GB Mac, MLX's GPU buffer cache can grow until macOS starts swapping heavily
(observed: training slowed ~6x with 4.7 GB swap in use). Capping the cache returns freed
GPU buffers to the system. Usage: same arguments as `mlx_lm.lora`.
"""
import sys

import mlx.core as mx
from mlx_lm import lora

mx.set_cache_limit(1 * 1024**3)  # 1 GB
sys.argv = ["mlx_lm.lora", *sys.argv[1:]]
lora.main()
