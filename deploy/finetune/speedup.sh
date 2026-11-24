#!/usr/bin/env bash
# Build causal-conv1d for Qwen3.5 training on an H100 pod: 7.2 s per step with it, 13.4 s without (fine-tune 4,
# 2026-11-16). finetune.sh runs this with a time limit and trains without it if it fails, so a failed build costs
# minutes, not the run.
#
# No prebuilt wheel exists for vLLM 0.33's torch (cu130), the pod's system nvcc (12.8) is rejected, and the CUDA
# pieces vLLM pulls in are mixed versions, which also fails. What worked on 2026-11-16 is a separate all-13.0 toolkit,
# each piece installed into its own fresh folder (pip --target will not merge into an existing one), then copied
# together. These are those exact steps and versions.
set -euo pipefail
LOG=/root/speedup.log
P=/root/venv/bin/pip
PY=/root/venv/bin/python
T=/root/cuda130full
H=$T/nvidia/cu13

if [ "$(nvidia-smi --query-gpu=compute_cap --format=csv,noheader | head -1)" != "9.0" ]; then
  echo "Not an H100 (compute capability 9.0): this recipe is built for sm_90 only; training without the speed-up."
  exit 1
fi
if $PY -c "import causal_conv1d" 2>/dev/null; then
  echo "causal-conv1d is already installed."
else
  rm -rf $T /root/nvvm130 /root/crt130 /root/cccl130
  $P install -q --target $T nvidia-cuda-nvcc==13.0.88 nvidia-cuda-runtime==13.0.96
  $P install -q --target /root/nvvm130 --no-deps nvidia-nvvm==13.0.88
  $P install -q --target /root/crt130 --no-deps nvidia-cuda-crt==13.0.88
  $P install -q --target /root/cccl130 --no-deps nvidia-cuda-cccl==13.0.85
  rm -rf $H/nvvm $H/include/crt
  cp -r /root/nvvm130/nvidia/cu13/nvvm $H/nvvm
  cp -r /root/crt130/nvidia/cu13/include/crt $H/include/crt
  ln -sf libcudart.so.13 $H/lib/libcudart.so
  # Each version, checked before the long build (nvcc must say release 13.0).
  $H/bin/nvcc --version | tail -2
  $P list --path $T 2>/dev/null | grep -iE "nvcc|runtime"
  $P list --path /root/nvvm130 2>/dev/null | grep -i nvvm
  $P list --path /root/crt130 2>/dev/null | grep -i crt
  $P list --path /root/cccl130 2>/dev/null | grep -i cccl
  $H/bin/nvcc --version | grep -q "release 13.0" || { echo "nvcc is not 13.0"; exit 1; }
  echo "Building causal-conv1d (about 10 minutes); the full log is in $LOG"
  CUDA_HOME=$H PATH=$H/bin:/root/venv/bin:/usr/bin:/bin CPATH=/root/cccl130/nvidia/cu13/include/cccl \
    LIBRARY_PATH=$H/lib TORCH_CUDA_ARCH_LIST=9.0 CAUSAL_CONV1D_FORCE_BUILD=TRUE MAX_JOBS=16 \
    $P install -v --no-build-isolation --no-deps causal-conv1d==1.7.0 > $LOG 2>&1
fi
# A real import and one call on the GPU: judged by the exit code, never by a printed word.
$PY - <<'EOF'
import torch
from causal_conv1d import causal_conv1d_fn

x = torch.randn(1, 8, 16, device="cuda", dtype=torch.bfloat16)
w = torch.randn(8, 4, device="cuda", dtype=torch.bfloat16)
y = causal_conv1d_fn(x, w)
torch.cuda.synchronize()
assert y.shape == x.shape and torch.isfinite(y).all()
EOF
echo "causal-conv1d works on the GPU."
